import asyncio
import io
from collections.abc import Generator
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256
from typing import Any, cast
from uuid import UUID

import pytest
import segno
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st
from PIL import Image
from pydantic import ValidationError

from app.auth import AuthSettings
from app.clock import MADRID, now
from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.execution import execute_tool
from app.main import create_app
from app.providers.documents import StoredArtifact, set_artifact_store
from app.registry import registry
from app.result import ToolResult
from app.tools.qr.generate.schemas import QrInput, QrOutput
from app.tools.qr.generate.tool import _encode, qr_generate  # pyright: ignore[reportPrivateUsage]

CTX = ToolContext(
    request_id="test",
    company_id="33333333-3333-4333-8333-333333333333",
    confirmed=True,
    scopes=frozenset({"documents.write"}),
)
CONTENT = "https://praxis.example/t/abc"


class FakeArtifactStore:
    def __init__(self) -> None:
        self.saved: list[dict[str, Any]] = []
        self.entries: dict[str, dict[str, str]] = {}

    async def find(self, *, company_id: str, index_key: str) -> StoredArtifact | None:
        entry = self.entries.get(index_key)
        if entry is None:
            return None
        return StoredArtifact(document_id=UUID(entry["document_id"]), path=entry["path"])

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
        path = f"{company_id}/{document_id}.{extension}"
        self.saved.append(
            {
                "company_id": company_id,
                "document_id": document_id,
                "document_type": document_type,
                "extension": extension,
                "content": content,
                "index_key": index_key,
            }
        )
        self.entries[index_key] = {"document_id": str(document_id), "path": path}
        return path


@pytest.fixture(autouse=True)
def fake_store() -> Generator[FakeArtifactStore, None, None]:
    store = FakeArtifactStore()
    set_artifact_store(store)
    yield store
    set_artifact_store(None)


def payload(**overrides: object) -> dict[str, Any]:
    value: dict[str, Any] = {"content": CONTENT}
    value.update(overrides)
    return value


def run_result(ctx: ToolContext = CTX, **kwargs: object) -> ToolResult[QrOutput]:
    return asyncio.run(qr_generate(QrInput.model_validate(payload(**kwargs)), ctx))


def run_envelope(ctx: ToolContext = CTX, **kwargs: object) -> dict[str, Any]:
    return asyncio.run(
        execute_tool(registry.get("qr.generate"), QrInput.model_validate(payload(**kwargs)), ctx)
    )


def assert_matrix_matches(
    png: bytes, content: str, *, error: str = "M", size_px: int = 512, border: int = 4
) -> None:
    """Verifica los módulos del PNG muestreando el centro de cada módulo."""
    code = segno.make(content, error=error)
    modules = len(code.matrix)
    total = modules + 2 * border
    with Image.open(io.BytesIO(png)) as image:
        assert image.size == (size_px, size_px)
        width, height = image.size
        for row_index, row in enumerate(code.matrix):
            for column_index, dark in enumerate(row):
                x = int((column_index + border + 0.5) * width / total)
                y = int((row_index + border + 0.5) * height / total)
                pixel = cast(int, image.getpixel((x, y)))
                assert (pixel < 128) is bool(dark)


def test_png_golden_case(fake_store: FakeArtifactStore) -> None:
    result = run_result()
    output = result.data

    assert output.format == "png"
    assert output.size_px == 512
    assert output.mime_type == "image/png"
    assert output.deduplicated is False
    assert output.tracking_url is None
    assert output.slug is None
    blob = fake_store.saved[0]["content"]
    assert blob.startswith(b"\x89PNG")
    assert output.checksum_sha256 == sha256(blob).hexdigest()
    assert fake_store.saved[0]["document_type"] == "qr"
    assert fake_store.saved[0]["extension"] == "png"
    assert_matrix_matches(blob, CONTENT)
    assert result.metadata_extra["effect"] == "document_created"
    assert result.metadata_extra["source"] == "qr_generator"


def test_svg_golden_case(fake_store: FakeArtifactStore) -> None:
    result = run_result(format="svg", size_px=999)
    output = result.data

    assert output.format == "svg"
    assert output.size_px == 999
    assert output.mime_type == "image/svg+xml"
    blob = fake_store.saved[0]["content"]
    assert blob.startswith(b"<?xml")
    expected = io.BytesIO()
    segno.make(CONTENT, error="M").save(expected, kind="svg", scale=1, border=4)
    assert blob == expected.getvalue()
    assert output.checksum_sha256 == sha256(blob).hexdigest()


def test_high_error_correction_uses_more_redundancy(fake_store: FakeArtifactStore) -> None:
    normal = run_result()
    robust = run_result(error_correction="H")

    assert robust.data.checksum_sha256 != normal.data.checksum_sha256
    assert_matrix_matches(fake_store.saved[1]["content"], CONTENT, error="H")


def test_deduplicates_same_content_and_params(fake_store: FakeArtifactStore) -> None:
    first = run_result()
    second = run_result()

    assert first.data.deduplicated is False
    assert second.data.deduplicated is True
    assert second.data.document_id == first.data.document_id
    assert second.data.path == first.data.path
    assert second.data.checksum_sha256 == sha256(fake_store.saved[0]["content"]).hexdigest()
    assert len(fake_store.saved) == 1
    assert second.metadata_extra["effect"] == "document_reused"


def test_different_params_create_new_artifact(fake_store: FakeArtifactStore) -> None:
    run_result(size_px=256)
    run_result(size_px=512)

    assert len(fake_store.saved) == 2
    assert fake_store.saved[0]["index_key"] != fake_store.saved[1]["index_key"]


@settings(max_examples=20, deadline=None)
@given(content=st.text(min_size=1, max_size=80, alphabet="abcABC0123 áéíóúñ:/-._?=&"))
def test_encoding_roundtrip(content: str) -> None:
    png = _encode(QrInput.model_validate({"content": content}))  # pyright: ignore[reportPrivateUsage]
    assert_matrix_matches(png, content)


@pytest.mark.parametrize(
    "overrides",
    [
        {"content": ""},
        {"content": "x" * 2001},
        {"size_px": 32},
        {"size_px": 2001},
        {"margin_modules": 11},
    ],
)
def test_schema_limits_are_rejected(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        QrInput.model_validate(payload(**overrides))


@pytest.mark.parametrize(
    "overrides",
    [
        {"expires_at": "2027-01-01T00:00:00+01:00"},
        {"track_scans": True, "content": "hola"},
        {"track_scans": True, "content": "javascript:alert(1)"},
        {"track_scans": True, "content": "/ruta/relativa"},
    ],
)
def test_tracking_relationships_are_rejected(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        QrInput.model_validate(payload(**overrides))


def test_past_expiry_is_rejected_before_service_check() -> None:
    expired = (now(MADRID) - timedelta(days=1)).isoformat()

    with pytest.raises(ToolError) as excinfo:
        run_result(track_scans=True, expires_at=expired)

    assert excinfo.value.code == ErrorCode.INVALID_PARAMS


def test_tracking_fails_closed_without_link_service() -> None:
    future = (now(MADRID) + timedelta(days=30)).isoformat()

    with pytest.raises(ToolError) as excinfo:
        run_result(track_scans=True, expires_at=future)

    assert excinfo.value.code == ErrorCode.PROVIDER_UNAVAILABLE
    with pytest.raises(ToolError) as no_expiry:
        run_result(track_scans=True)
    assert no_expiry.value.code == ErrorCode.PROVIDER_UNAVAILABLE


def test_unconfigured_store_fails_closed() -> None:
    set_artifact_store(None)

    with pytest.raises(ToolError) as excinfo:
        run_result()

    assert excinfo.value.code == ErrorCode.PROVIDER_UNAVAILABLE


def test_missing_scope_is_denied() -> None:
    with pytest.raises(ToolError) as excinfo:
        run_envelope(replace(CTX, scopes=frozenset()))

    assert excinfo.value.code == ErrorCode.PERMISSION_DENIED


def test_rest_smoke(fake_store: FakeArtifactStore) -> None:
    with TestClient(create_app(AuthSettings())) as client:
        response = client.post(
            "/api/tools/qr.generate",
            json={"content": CONTENT, "size_px": 128},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["tool"] == "qr.generate"
    assert body["data"]["mime_type"] == "image/png"
    assert body["data"]["size_px"] == 128
