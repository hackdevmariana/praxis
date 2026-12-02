import asyncio
from datetime import UTC, datetime

import httpx
import pytest
import respx
from httpx import Response

from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.tools.audit.web_basic import client
from app.tools.audit.web_basic.schemas import AuditWebBasicInput
from app.tools.audit.web_basic.tool import audit_web_basic, clear_cache


def _run(params: AuditWebBasicInput):
    ctx = ToolContext(
        company_id=None,
        user_id="u1",
        scopes=frozenset({"audit.read"}),
        request_id="r1",
    )
    return asyncio.run(audit_web_basic(params, ctx))


def _tls(valid: bool = True, days: int = 120) -> client.TlsRawInfo:
    return client.TlsRawInfo(
        enabled=True,
        valid=valid,
        issuer="Let's Encrypt",
        expires_at=datetime(2027, 1, 1, tzinfo=UTC),
        days_remaining=days if valid else 0,
    )


async def _public_resolve(_host: str, _port: int) -> list[str]:
    return ["93.184.216.34"]


async def _tls_ok(_host: str, _port: int = 443) -> client.TlsRawInfo:
    return _tls()


async def _tls_bad(_host: str, _port: int = 443) -> client.TlsRawInfo:
    return _tls(valid=False)


@pytest.fixture(autouse=True)
def _clean() -> None:
    clear_cache()


@respx.mock
def test_golden_score_70(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client, "resolve_ips", _public_resolve)
    monkeypatch.setattr(client, "probe_tls", _tls_ok)
    respx.get("https://example.com/").mock(
        return_value=Response(
            200,
            headers={
                "x-content-type-options": "nosniff",
                "referrer-policy": "no-referrer",
                "permissions-policy": "geolocation=()",
                "server": "nginx",
            },
        )
    )
    result = _run(AuditWebBasicInput(url="https://example.com"))
    out = result.data
    assert out.score == 70
    codes = {i.code for i in out.issues}
    assert {"missing_hsts", "missing_csp", "missing_xfo", "server_exposed"} <= codes
    assert out.headers_present["x-content-type-options"] is True


@respx.mock
def test_redirect_to_private_ip_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_resolve(host: str, _port: int) -> list[str]:
        if host == "example.com":
            return ["93.184.216.34"]
        if host == "internal.local":
            return ["10.0.0.5"]
        return ["93.184.216.34"]

    monkeypatch.setattr(client, "resolve_ips", fake_resolve)
    monkeypatch.setattr(client, "probe_tls", _tls_ok)
    respx.get("https://example.com/").mock(
        return_value=Response(302, headers={"location": "http://internal.local/admin"})
    )
    with pytest.raises(ToolError) as exc:
        _run(AuditWebBasicInput(url="https://example.com"))
    assert exc.value.code == ErrorCode.INVALID_PARAMS
    assert exc.value.details.get("reason") == "ssrf_blocked"


def test_literal_private_ip_blocked() -> None:
    with pytest.raises(ToolError) as exc:
        _run(AuditWebBasicInput(url="http://127.0.0.1"))
    assert exc.value.code == ErrorCode.INVALID_PARAMS


@respx.mock
def test_too_many_redirects(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client, "resolve_ips", _public_resolve)
    monkeypatch.setattr(client, "probe_tls", _tls_ok)
    for i in range(6):
        host = f"https://example.com/{i}"
        target = f"https://example.com/{i + 1}"
        respx.get(host).mock(return_value=Response(302, headers={"location": target}))
    respx.get("https://example.com/6").mock(return_value=Response(200))
    result = _run(AuditWebBasicInput(url="https://example.com/0"))
    codes = {i.code for i in result.data.issues}
    assert "too_many_redirects" in codes


@respx.mock
def test_non_2xx_3xx_is_medium(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client, "resolve_ips", _public_resolve)
    monkeypatch.setattr(client, "probe_tls", _tls_ok)
    respx.get("https://example.com/").mock(return_value=Response(404))
    result = _run(AuditWebBasicInput(url="https://example.com"))
    issue = next(i for i in result.data.issues if i.code == "non_2xx_3xx")
    assert issue.severity == "medium"


@respx.mock
def test_http_no_https_caps_score(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client, "resolve_ips", _public_resolve)
    respx.get("http://example.com/").mock(return_value=Response(200))
    result = _run(AuditWebBasicInput(url="http://example.com", check_tls=False))
    assert result.data.score <= 50
    assert any(i.code == "no_https" for i in result.data.issues)


@respx.mock
def test_tls_invalid_caps_score(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client, "resolve_ips", _public_resolve)
    monkeypatch.setattr(client, "probe_tls", _tls_bad)
    headers = {
        "strict-transport-security": "max-age=1",
        "content-security-policy": "default-src 'self'",
        "x-content-type-options": "nosniff",
        "x-frame-options": "DENY",
        "referrer-policy": "no-referrer",
        "permissions-policy": "geolocation=()",
    }
    respx.get("https://example.com/").mock(return_value=Response(200, headers=headers))
    result = _run(AuditWebBasicInput(url="https://example.com"))
    assert result.data.score <= 50
    assert any(i.code == "tls_invalid" for i in result.data.issues)


@respx.mock
def test_timeout_provider_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client, "resolve_ips", _public_resolve)

    def raise_timeout(_request: httpx.Request) -> Response:
        raise httpx.ReadTimeout("timeout")

    respx.get("https://example.com/").mock(side_effect=raise_timeout)
    with pytest.raises(ToolError) as exc:
        _run(AuditWebBasicInput(url="https://example.com"))
    assert exc.value.code == ErrorCode.PROVIDER_UNAVAILABLE


def test_invalid_scheme() -> None:
    with pytest.raises(ToolError) as exc:
        _run(AuditWebBasicInput(url="ftp://example.com"))
    assert exc.value.code == ErrorCode.INVALID_PARAMS


def test_schema_timeout_bounds() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        AuditWebBasicInput(url="https://example.com", timeout_ms=10)
