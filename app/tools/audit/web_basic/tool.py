from datetime import timedelta
from urllib.parse import urlsplit

from app.clock import now
from app.context import ToolContext
from app.providers.cache import TTLCache
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.audit.web_basic import client
from app.tools.audit.web_basic.client import FetchResult, TlsRawInfo
from app.tools.audit.web_basic.schemas import (
    AuditIssue,
    AuditWebBasicInput,
    AuditWebBasicOutput,
    TlsInfo,
)

_CACHE_TTL = timedelta(hours=24)
_CACHE: TTLCache[AuditWebBasicOutput] = TTLCache()
_HEADERS = [
    "strict-transport-security",
    "content-security-policy",
    "x-content-type-options",
    "x-frame-options",
    "referrer-policy",
    "permissions-policy",
]
_SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def clear_cache() -> None:
    _CACHE.clear()


def _severity_sorted(issues: list[AuditIssue]) -> list[AuditIssue]:
    return sorted(issues, key=lambda i: (_SEVERITY_ORDER[i.severity], i.code))


def _score(
    headers_present: dict[str, bool], status_code: int | None, tls: TlsInfo, final_url: str
) -> tuple[int, list[AuditIssue]]:
    score = 100
    issues: list[AuditIssue] = []

    deductions = {
        "strict-transport-security": (10, "missing_hsts", "Falta Strict-Transport-Security."),
        "content-security-policy": (10, "missing_csp", "Falta Content-Security-Policy."),
        "x-content-type-options": (5, "missing_xcto", "Falta X-Content-Type-Options."),
        "x-frame-options": (5, "missing_xfo", "Falta X-Frame-Options."),
        "referrer-policy": (5, "missing_referrer_policy", "Falta Referrer-Policy."),
        "permissions-policy": (5, "missing_permissions_policy", "Falta Permissions-Policy."),
    }
    for header, (points, code, msg) in deductions.items():
        if not headers_present.get(header, False):
            score -= points
            issues.append(AuditIssue(severity="low", code=code, message=msg))

    if headers_present.get("server", False):
        score -= 5
        issues.append(
            AuditIssue(
                severity="low",
                code="server_exposed",
                message="La cabecera Server expone información del servidor.",
            )
        )

    if status_code is None or status_code < 200 or status_code >= 400:
        score -= 10
        issues.append(
            AuditIssue(
                severity="medium",
                code="non_2xx_3xx",
                message="La respuesta HTTP no está en el rango 2xx/3xx.",
            )
        )

    scheme = urlsplit(final_url).scheme
    if scheme != "https":
        issues.append(AuditIssue(severity="high", code="no_https", message="La URL no usa HTTPS."))
        score = min(score, 50)

    if tls.enabled and tls.valid is False:
        issues.append(
            AuditIssue(
                severity="high",
                code="tls_invalid",
                message="El certificado TLS no es válido o está caducado.",
            )
        )
        score = min(score, 50)

    return max(score, 0), _severity_sorted(issues)


async def _build_output(params: AuditWebBasicInput) -> AuditWebBasicOutput:
    normalized = client.normalize_url(params.url)
    fetch: FetchResult | None = None
    try:
        fetch = await client.fetch_head_or_get(normalized, timeout_ms=params.timeout_ms)
    except Exception:
        # will be re-raised below; fetch stays None
        raise

    final_parts = urlsplit(fetch.final_url)
    is_https = final_parts.scheme == "https"

    if params.check_tls and is_https:
        tls_raw: TlsRawInfo = await client.probe_tls(
            final_parts.hostname or "", final_parts.port or 443
        )
    else:
        tls_raw = TlsRawInfo(
            enabled=is_https, valid=None, issuer=None, expires_at=None, days_remaining=None
        )

    tls = TlsInfo(
        enabled=tls_raw.enabled,
        valid=tls_raw.valid,
        issuer=tls_raw.issuer,
        expires_at=tls_raw.expires_at,
        days_remaining=tls_raw.days_remaining,
    )

    headers_present = {h: h in fetch.headers for h in _HEADERS}
    headers_present["server"] = "server" in fetch.headers

    score, issues = _score(headers_present, fetch.status_code, tls, fetch.final_url)
    if fetch.redirect_count > 5:
        issues = _severity_sorted(
            [
                *issues,
                AuditIssue(
                    severity="high",
                    code="too_many_redirects",
                    message="Se excedió el máximo de redirecciones.",
                ),
            ]
        )
        score = max(score, 0)

    return AuditWebBasicOutput(
        url=fetch.final_url,
        status_code=fetch.status_code,
        response_time_ms=fetch.response_time_ms,
        tls=tls,
        headers_present=headers_present,
        score=score,
        issues=issues,
        checked_at=now(),
    )


@tool(
    name="audit.web_basic",
    version="0.1.0",
    title="Auditoría web básica",
    permissions=["audit.read"],
    data_classification="public",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    open_world=True,
    mcp_description=(
        "Auditoría web básica: cabeceras de seguridad, TLS y scoring 0-100. "
        "No ejecuta JavaScript ni escanea vulnerabilidades."
    ),
)
async def audit_web_basic(
    params: AuditWebBasicInput,
    ctx: ToolContext,
) -> ToolResult[AuditWebBasicOutput]:
    key = f"{client.normalize_url(params.url)}|{params.check_tls}"
    cached = _CACHE.get(key)
    if cached is not None:
        return tool_result(
            cached.value,
            metadata_extra={
                "source": "web_basic_audit",
                "source_type": "external_probe",
                "retrieved_at": cached.retrieved_at,
                "valid_until": cached.valid_until,
            },
        )

    output = await _build_output(params)
    entry = _CACHE.set(key, output, _CACHE_TTL)
    return tool_result(
        output,
        metadata_extra={
            "source": "web_basic_audit",
            "source_type": "external_probe",
            "retrieved_at": entry.retrieved_at,
            "valid_until": entry.valid_until,
        },
    )
