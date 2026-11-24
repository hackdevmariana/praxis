import io
import json
from typing import Any
from uuid import uuid4

import pytest
from botocore.response import StreamingBody
from botocore.stub import Stubber

from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.providers.s3_document_adapters import S3Config, S3DocumentRepository, S3DocumentStore


def _body_bytes(payload: bytes) -> StreamingBody:
    return StreamingBody(io.BytesIO(payload), len(payload))


CTX = ToolContext(request_id="test", company_id=str(uuid4()), scopes=frozenset({"*"}))
COMPANY = CTX.company_id or ""


def _store() -> tuple[S3DocumentStore, Any]:
    store = S3DocumentStore(S3Config(bucket="praxis-docs", region_name="us-east-1"))
    return store, Stubber(store._client)  # pyright: ignore[reportPrivateUsage]


def test_save_and_get_roundtrip() -> None:
    store, stubber = _store()
    repo = S3DocumentRepository(store.config, client=store._client)  # pyright: ignore[reportPrivateUsage]
    document_id = uuid4()
    pdf = b"%PDF-1.7 fake"
    key = f"{COMPANY}/{document_id}.pdf"
    index_key = f"{COMPANY}/documents.json"
    index_body = json.dumps(
        {"F-2026-0001": {"document_id": str(document_id), "filename": f"{document_id}.pdf"}}
    ).encode()

    stubber.add_response(
        "put_object",
        {},
        {"Bucket": "praxis-docs", "Key": key, "Body": pdf, "ContentType": "application/pdf"},
    )
    stubber.add_client_error(
        "get_object",
        service_error_code="NoSuchKey",
        expected_params={"Bucket": "praxis-docs", "Key": index_key},
    )
    stubber.add_response(
        "put_object",
        {},
        {
            "Bucket": "praxis-docs",
            "Key": index_key,
            "Body": index_body,
            "ContentType": "application/json",
            "IfNoneMatch": "*",
        },
    )
    stubber.add_response(
        "get_object",
        {"Body": _body_bytes(index_body), "ETag": '"etag-1"'},
        {"Bucket": "praxis-docs", "Key": index_key},
    )
    stubber.add_response(
        "get_object",
        {"Body": _body_bytes(pdf), "ETag": '"etag-2"'},
        {"Bucket": "praxis-docs", "Key": key},
    )

    import asyncio

    with stubber:
        path = asyncio.run(
            store.save(
                company_id=COMPANY,
                document_id=document_id,
                document_type="invoice",
                number="F-2026-0001",
                issue_date=__import__("datetime").date(2026, 1, 1),
                pdf=pdf,
            )
        )
        found = asyncio.run(repo.get(company_id=COMPANY, document_id=document_id))

    assert path == key
    assert found is not None
    assert found.content == pdf
    assert found.filename == f"{document_id}.pdf"


def test_next_number_retries_on_conditional_conflict() -> None:
    store, stubber = _store()
    key = f"{COMPANY}/sequences/invoice_2026_DEFAULT.json"
    stubber.add_response(
        "get_object",
        {"Body": _body_bytes(b"1"), "ETag": '"e1"'},
        {"Bucket": "praxis-docs", "Key": key},
    )
    stubber.add_client_error(
        "put_object",
        service_error_code="PreconditionFailed",
        service_message="conflict",
        http_status_code=412,
        expected_params={
            "Bucket": "praxis-docs",
            "Key": key,
            "Body": b"2",
            "ContentType": "application/json",
            "IfMatch": '"e1"',
        },
    )
    stubber.add_response(
        "get_object",
        {"Body": _body_bytes(b"2"), "ETag": '"e2"'},
        {"Bucket": "praxis-docs", "Key": key},
    )
    stubber.add_response(
        "put_object",
        {},
        {
            "Bucket": "praxis-docs",
            "Key": key,
            "Body": b"3",
            "ContentType": "application/json",
            "IfMatch": '"e2"',
        },
    )

    import asyncio

    with stubber:
        number = asyncio.run(
            store.next_number(company_id=COMPANY, year=2026, series=None, document_type="invoice")
        )

    assert number == "I-2026-0003"


def test_signed_url_uses_configured_ttl() -> None:
    store, _ = _store()

    class _FakeClient:
        def generate_presigned_url(self, op: str, Params: dict[str, Any], ExpiresIn: int) -> str:
            return f"{op}:{Params['Key']}:{ExpiresIn}"

    store._client = _FakeClient()  # pyright: ignore[reportPrivateUsage]

    import asyncio

    url = asyncio.run(store.signed_url(company_id=COMPANY, filename="doc.pdf"))
    assert url == f"get_object:{COMPANY}/doc.pdf:900"


def test_save_artifact_rejects_unknown_extension() -> None:
    store, _ = _store()
    import asyncio

    with pytest.raises(ToolError) as error:
        asyncio.run(
            store.save_artifact(
                company_id=COMPANY,
                document_id=uuid4(),
                document_type="rfp",
                extension="txt",
                content=b"x",
                index_key="k",
            )
        )

    assert error.value.code == ErrorCode.INVALID_PARAMS
