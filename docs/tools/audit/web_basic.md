---
estado: v2
version: 0.1.0
tool: audit.web_basic
---

# `audit.web_basic` — Auditoría web básica

## 1. Metadatos

| Campo | Valor |
|---|---|
| Permisos | `audit.read` |
| Clasificación | `public` |
| read_only | true |
| idempotent | true |
| requires_confirmation | false |
| Provider | HTTP directo endurecido (cabeceras/TLS) |
| Caché | 24 h por `(url, check_tls)` |

## 2. Semántica exacta

Auditoría **básica** de presencia web. No ejecuta JavaScript, no escanea vulnerabilidades ni descubre subdominios.

- **Método:** petición GET con `follow_redirects=False`, sin cookies/credenciales, `timeout_ms` configurable (1000-20000, defecto 8000). Se inspeccionan cabeceras y TLS; el cuerpo no se consume.
- **Anti-SSRF (obligatorio):** solo `http/https`, puertos 80/443, sin credenciales en URL. Antes de cada petición (incluidos redirects) se resuelve DNS y se rechaza si **cualquier** IP es privada/loopback/link-local/multicast/reserved/unspecified o de metadatos cloud (169.254.169.254, 100.100.100.200) → `invalid_params` con `details.reason=ssrf_blocked`.
- **Redirects:** máximo 5 saltos; cada destino se revalida. `>5` → issue `high too_many_redirects`.
- **TLS:** si `check_tls=true` y la URL es `https`, se sondea el certificado (cadena por defecto del sistema, SNI, `notAfter`). Error de verificación/caducidad → `tls.valid=false` + issue `high`. `check_tls=false` → `tls.valid=null`.
- **Scoring** (documentado, determinista):
  - base 100;
  - -10 sin `Strict-Transport-Security`; -10 sin `Content-Security-Policy`; -5 sin `X-Content-Type-Options`; -5 sin `X-Frame-Options`; -5 sin `Referrer-Policy`; -5 sin `Permissions-Policy`;
  - -5 si expone `Server`; -10 si `status_code` no está en 2xx/3xx;
  - si `no_https` o TLS inválido/caducado → `score = min(score, 50)`;
  - `score = max(score, 0)`.
- **Issues:** cabecera ausente (`low`), `server_exposed` (`low`), `non_2xx_3xx` (`medium`), `no_https`/`tls_invalid`/`tls_expired`/`too_many_redirects` (`high`); ordenadas por severidad y código.

## 3. Contrato Pydantic

```python
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AuditWebBasicInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=8)
    timeout_ms: int = Field(default=8000, ge=1000, le=20000)
    check_tls: bool = True


class TlsInfo(BaseModel):
    enabled: bool
    valid: bool | None
    issuer: str | None
    expires_at: datetime | None
    days_remaining: int | None


class AuditIssue(BaseModel):
    severity: Literal["low", "medium", "high"]
    code: str
    message: str


class AuditWebBasicOutput(BaseModel):
    url: str
    status_code: int | None
    response_time_ms: int | None
    tls: TlsInfo
    headers_present: dict[str, bool]
    score: int = Field(ge=0, le=100)
    issues: list[AuditIssue]
    checked_at: datetime
```

## 4. Matriz de casos

| Caso | Entrada | Resultado |
|---|---|---|
| Golden | `https://example.com` con `xcto/referrer/permissions/server` presentes, sin hsts/csp/xfo, 200, TLS válido | `score=70`, issues `missing_csp, missing_hsts, missing_xfo, server_exposed` |
| Redirect a IP privada | 302 → `http://10.0.0.5/...` | `invalid_params`, `reason=ssrf_blocked` |
| IP privada literal | `http://127.0.0.1` | `invalid_params`, `ssrf_blocked` |
| Demasiados redirects | >5 saltos | issue `high too_many_redirects` |
| Status 404 | respuesta 404 | issue `medium non_2xx_3xx`, -10 |
| HTTP sin TLS | `http://...`, `check_tls=false` | issue `high no_https`, `score<=50` |
| TLS caducado/inválido | cert inválido | issue `high tls_invalid`, `score<=50` |
| Timeout | httpx timeout | `provider_unavailable` |
| Esquema inválido | `ftp://...` | `invalid_params` |
| timeout_ms fuera de rango | `timeout_ms=10` | `ValidationError` (schema) |

## 5. Decisiones y pendientes

- **Decisión (v2)**: anti-SSRF con validación DNS por salto; riesgo residual de DNS rebinding (TOCTOU) documentado en `docs/07-security.md`. Pinning de IP fuera de alcance.
- **Decisión (v2)**: scoring determinista cerrado según §2; golden case score 70.
- **Decisión (v2)**: caché 24h por `(url, check_tls)`.
- **Pendiente**: cookies Secure/HttpOnly/SameSite (requiere inspección de `Set-Cookie` con política de producto).
- **Pendiente**: pinning de IP post-resolución para mitigar TOCTOU.
- **Pendiente**: integración con Lighthouse/PageSpeed y RDAP (backlog de proveedores).
