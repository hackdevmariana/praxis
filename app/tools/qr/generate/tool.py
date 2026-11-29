import asyncio
import hashlib
import io
import json
from uuid import uuid4

import segno
from PIL import Image

from app.clock import MADRID, now
from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.providers.documents import get_artifact_store
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.qr.generate.schemas import QrFormat, QrInput, QrOutput

_MIME_TYPES = {
    QrFormat.png: "image/png",
    QrFormat.svg: "image/svg+xml",
}


def _encode(params: QrInput) -> bytes:
    """Codifica el QR de forma determinista, sin depender de reloj ni de red."""
    code = segno.make(params.content, error=params.error_correction.value)
    buffer = io.BytesIO()
    if params.format is QrFormat.svg:
        code.save(buffer, kind="svg", scale=1, border=params.margin_modules)
        return buffer.getvalue()
    code.save(buffer, kind="png", scale=1, border=params.margin_modules)
    buffer.seek(0)
    with Image.open(buffer) as image:
        resized = image.convert("L").resize(  # pyright: ignore[reportUnknownMemberType]
            (params.size_px, params.size_px), Image.Resampling.LANCZOS
        )
        output = io.BytesIO()
        resized.save(output, format="PNG")
    return output.getvalue()


def _index_key(params: QrInput) -> str:
    canonical = json.dumps(
        params.model_dump(mode="json"),
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return "qr:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@tool(
    name="qr.generate",
    version="1.0.0",
    title="Generar código QR",
    permissions=["documents.write"],
    data_classification="public",
    read_only=False,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Genera un código QR PNG o SVG a partir de texto o una URL y lo guarda como "
        "documento del tenant. Es determinista y deduplica por contenido y parámetros. "
        "El seguimiento de escaneos requiere el servicio de enlaces (v3) y falla si no "
        "está disponible; nunca envía el contenido a terceros."
    ),
)
async def qr_generate(params: QrInput, ctx: ToolContext) -> ToolResult[QrOutput]:
    if params.track_scans:
        expires_at = params.expires_at
        if expires_at is not None:
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=MADRID)
            if expires_at <= now(MADRID):
                raise ToolError(
                    ErrorCode.INVALID_PARAMS,
                    "expires_at debe ser una fecha futura.",
                    details={"expires_at": expires_at.isoformat()},
                )
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            "El seguimiento de escaneos requiere el servicio de enlaces (v3), no disponible.",
        )

    content = await asyncio.to_thread(_encode, params)
    checksum = hashlib.sha256(content).hexdigest()
    index_key = _index_key(params)
    store = get_artifact_store(ctx)
    existing = await store.find(
        company_id=ctx.company_id or "",
        index_key=index_key,
    )

    if existing is not None:
        output = QrOutput(
            document_id=str(existing.document_id),
            path=existing.path,
            format=params.format,
            size_px=params.size_px,
            mime_type=_MIME_TYPES[params.format],
            checksum_sha256=checksum,
            deduplicated=True,
            tracking_url=None,
            slug=None,
        )
    else:
        document_id = uuid4()
        path = await store.save_artifact(
            company_id=ctx.company_id or "",
            document_id=document_id,
            document_type="qr",
            extension=params.format.value,
            content=content,
            index_key=index_key,
        )
        output = QrOutput(
            document_id=str(document_id),
            path=path,
            format=params.format,
            size_px=params.size_px,
            mime_type=_MIME_TYPES[params.format],
            checksum_sha256=checksum,
            deduplicated=False,
            tracking_url=None,
            slug=None,
        )

    return tool_result(
        output,
        metadata_extra={
            "source": "qr_generator",
            "source_type": "internal",
            "result_type": "mutation",
            "is_estimated": False,
            "effect": "document_reused" if output.deduplicated else "document_created",
            "document_hash_sha256": checksum,
        },
        summary=f"QR {params.format.value} de {params.size_px} px generado.",
    )
