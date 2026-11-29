from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any, TypeVar, cast
from uuid import UUID

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.errors import ErrorCode, ToolError
from app.providers.documents import StoredArtifact, StoredDocument

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class S3Config:
    bucket: str
    endpoint_url: str | None = None
    region_name: str | None = "us-east-1"
    access_key_id: str | None = None
    secret_access_key: str | None = None
    force_path_style: bool = False
    signed_url_ttl_seconds: int = 900
    server_side_encryption: str | None = None


def _is_conditional_failure(error: ClientError) -> bool:
    response = cast(dict[str, Any], error.response)
    err = cast(dict[str, Any], response.get("Error", {}))
    code = str(err.get("Code", ""))
    meta = cast(dict[str, Any], response.get("ResponseMetadata", {}))
    status = int(cast(int, meta.get("HTTPStatusCode", 0)))
    return code in {"PreconditionFailed", "ConditionalRequestConflict"} or status in {412, 409}


class S3DocumentStore:
    """S3/MinIO document store. All state (blobs, sequences, index) lives in S3."""

    def __init__(self, config: S3Config, *, client: Any | None = None) -> None:
        self.config = config
        client_any = cast(
            Any,
            boto3.client(  # pyright: ignore[reportUnknownMemberType]
                "s3",
                endpoint_url=config.endpoint_url,
                region_name=config.region_name,
                aws_access_key_id=config.access_key_id,
                aws_secret_access_key=config.secret_access_key,
                config=Config(
                    s3={"addressing_style": "path" if config.force_path_style else "auto"}
                ),
            ),
        )
        self._client: Any = client or client_any

    async def number_exists(self, *, company_id: str, number: str, document_type: str) -> bool:
        company = self.company(company_id)
        index, _ = await self._read_index(company)
        return number in index

    async def next_number(
        self,
        *,
        company_id: str,
        year: int,
        series: str | None,
        document_type: str,
    ) -> str:
        company = self.company(company_id)
        key = f"{company}/sequences/{document_type}_{year}_{series or 'DEFAULT'}.json"
        for _ in range(8):
            current, etag = await self._get_json(key, default=0)
            next_value = int(current) + 1
            body = json.dumps(next_value).encode()
            extra: dict[str, Any] = {}
            if etag is None:
                extra["IfNoneMatch"] = "*"
            else:
                extra["IfMatch"] = etag
            try:
                await self._put_object(key=key, body=body, content_type="application/json", **extra)
            except ToolError as error:
                if error.code == ErrorCode.CONFLICT:
                    continue
                raise
            prefix = series or document_type[:1].upper()
            return f"{prefix}-{year}-{next_value:04d}"
        raise ToolError(ErrorCode.CONFLICT, "No se pudo asignar número de documento en S3.")

    async def save(
        self,
        *,
        company_id: str,
        document_id: UUID,
        document_type: str,
        number: str,
        issue_date: date,
        pdf: bytes,
    ) -> str:
        company = self.company(company_id)
        filename = f"{document_id}.pdf"
        key = f"{company}/{filename}"
        await self._put_object(key=key, body=pdf, content_type="application/pdf")
        await self._update_index(
            company,
            index_key=number,
            value={"document_id": str(document_id), "filename": filename},
        )
        return f"{company}/{filename}"

    async def find(
        self,
        *,
        company_id: str,
        index_key: str,
    ) -> StoredArtifact | None:
        company = self.company(company_id)
        index, _ = await self._read_index(company)
        entry = index.get(index_key)
        if not isinstance(entry, dict):
            return None
        value = cast(dict[str, Any], entry)
        raw_id = value.get("document_id")
        raw_name = value.get("filename")
        if not isinstance(raw_id, str) or not isinstance(raw_name, str):
            return None
        try:
            document_id = UUID(raw_id)
        except ValueError:
            return None
        return StoredArtifact(document_id=document_id, path=f"{company}/{raw_name}")

    async def save_artifact(
        self,
        *,
        company_id: str,
        document_id: UUID,
        document_type: str,
        extension: str,
        content: bytes,
        index_key: str,
    ) -> str:
        if extension not in {"md", "pdf", "png", "svg"}:
            raise ToolError(ErrorCode.INVALID_PARAMS, "Extensión de documento no soportada.")
        company = self.company(company_id)
        filename = f"{document_id}.{extension}"
        key = f"{company}/{filename}"
        content_types = {
            "pdf": "application/pdf",
            "png": "image/png",
            "svg": "image/svg+xml",
        }
        content_type = content_types.get(extension, "text/markdown; charset=utf-8")
        await self._put_object(key=key, body=content, content_type=content_type)
        await self._update_index(
            company,
            index_key=index_key,
            value={
                "document_id": str(document_id),
                "filename": filename,
                "document_type": document_type,
            },
        )
        return f"{company}/{filename}"

    async def signed_url(self, *, company_id: str, filename: str) -> str:
        company = self.company(company_id)
        key = f"{company}/{filename}"
        return await self._call(
            self._client.generate_presigned_url,
            "get_object",
            Params={"Bucket": self.config.bucket, "Key": key},
            ExpiresIn=self.config.signed_url_ttl_seconds,
        )

    async def read_index(self, company: str) -> dict[str, Any]:
        index, _ = await self._read_index(company)
        return index

    async def _read_index(self, company: str) -> tuple[dict[str, Any], str | None]:
        index, etag = await self._get_json(f"{company}/documents.json", default={})
        if not isinstance(index, dict):
            return {}, etag
        return cast(dict[str, Any], index), etag

    async def _update_index(self, company: str, *, index_key: str, value: dict[str, Any]) -> None:
        key = f"{company}/documents.json"
        for _ in range(8):
            index, etag = await self._read_index(company)
            index[index_key] = value
            body = json.dumps(index).encode()
            extra: dict[str, Any] = {}
            if etag is None:
                extra["IfNoneMatch"] = "*"
            else:
                extra["IfMatch"] = etag
            try:
                await self._put_object(key=key, body=body, content_type="application/json", **extra)
                return
            except ToolError as error:
                if error.code == ErrorCode.CONFLICT:
                    continue
                raise
        raise ToolError(ErrorCode.CONFLICT, "No se pudo actualizar el índice de documentos en S3.")

    async def get_object_bytes(self, key: str) -> bytes | None:
        try:
            response = await self._call(
                self._client.get_object,  # type: ignore[attr-defined]
                Bucket=self.config.bucket,
                Key=key,
            )
        except ToolError as error:
            if error.details.get("s3_code") in {"NoSuchKey", "404", "NotFound"}:
                return None
            raise
        body = await self._call(response["Body"].read)  # type: ignore[index]
        return cast(bytes, body)

    async def _get_json(self, key: str, *, default: Any) -> tuple[Any, str | None]:
        try:
            response = await self._call(
                self._client.get_object,  # type: ignore[attr-defined]
                Bucket=self.config.bucket,
                Key=key,
            )
        except ToolError as error:
            if error.details.get("s3_code") in {"NoSuchKey", "404", "NotFound"}:
                return default, None
            raise
        body = await self._call(response["Body"].read)  # type: ignore[index]
        etag = cast(str | None, response.get("ETag"))  # type: ignore[union-attr]
        return json.loads(cast(bytes, body)), etag

    async def _put_object(
        self,
        *,
        key: str,
        body: bytes,
        content_type: str,
        **extra: Any,
    ) -> None:
        params: dict[str, Any] = {
            "Bucket": self.config.bucket,
            "Key": key,
            "Body": body,
            "ContentType": content_type,
            **extra,
        }
        if self.config.server_side_encryption:
            params["ServerSideEncryption"] = self.config.server_side_encryption
        await self._call(self._client.put_object, **params)  # type: ignore[attr-defined]

    async def _call(self, func: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        try:
            return await asyncio.to_thread(func, *args, **kwargs)
        except ClientError as error:
            if _is_conditional_failure(error):
                raise ToolError(
                    ErrorCode.CONFLICT, "Conflicto de escritura concurrente en S3."
                ) from error
            response = cast(dict[str, Any], error.response)
            err = cast(dict[str, Any], response.get("Error", {}))
            code = str(err.get("Code", "unknown"))
            raise ToolError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                "El almacén S3 no está disponible.",
                details={"s3_code": code},
            ) from error
        except (BotoCoreError, OSError) as error:
            raise ToolError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                "El almacén S3 no está disponible.",
            ) from error

    def company(self, company_id: str) -> str:
        try:
            return str(UUID(company_id))
        except ValueError as error:
            raise ToolError(
                ErrorCode.INVALID_PARAMS,
                "company_id debe ser un UUID válido para el almacén S3.",
            ) from error


class S3DocumentRepository:
    """Reads documents stored by S3DocumentStore."""

    def __init__(self, config: S3Config, *, client: Any | None = None) -> None:
        self.store = S3DocumentStore(config, client=client)

    async def get(self, *, company_id: str, document_id: UUID) -> StoredDocument | None:
        company = self.store.company(company_id)
        index = await self.store.read_index(company)
        match: dict[str, Any] | None = None
        for metadata in index.values():
            if not isinstance(metadata, dict):
                continue
            entry = cast(dict[str, Any], metadata)
            if entry.get("document_id") == str(document_id):
                match = entry
                break
        if match is None:
            return None
        key = f"{company}/{match['filename']}"
        body = await self.store.get_object_bytes(key)
        if body is None:
            return None
        return StoredDocument(
            document_id=document_id,
            company_id=company_id,
            filename=str(match["filename"]),
            content=body,
        )
