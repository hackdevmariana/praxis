---
estado: v2
version: 0.1.0
tool: finance.accounting_snapshot
---

# `finance.accounting_snapshot` — Instantánea contable de Holded

## 1. Metadatos

| Campo | Valor |
|---|---|
| Permisos | `finance.read` |
| Clasificación | `business` |
| read_only | true |
| idempotent | true |
| requires_confirmation | false |
| Provider | Holded API v2 (sandbox) |
| Caché | 5 min por `company_id`, periodo y filtro de cuenta |
| Perfiles | `praxis-biz` |

## 2. Semántica exacta

Devuelve el plan de cuentas y, opcionalmente, los apuntes de Holded para un periodo cerrado.

- `date_from` y `date_to` son obligatorios; si `date_to < date_from` → `invalid_params`.
- `account_number` filtra los apuntes por cuenta contable; `null` incluye todas.
- `include_entries` por defecto `true`. Si es `false`, no se consulta `/api/v2/ledger-entries`.
- Cuentas: `GET /api/v2/accounting-accounts`, con `balance = debit − credit`.
- Apuntes: `GET /api/v2/ledger-entries`, paginado con `limit=200` y `cursor`; máximo `PRAXIS_HOLDED_MAX_PAGES` páginas (10 por defecto).
- Totales `total_debit`, `total_credit` y `net_balance = total_debit − total_credit`, con 2 decimales y `ROUND_HALF_UP`.
- `has_more=true` indica que quedan páginas por recuperar; la tool añade el aviso `pagination_incomplete`.
- Avisos: `no_accounts` si no hay cuentas; `no_entries` si se pidieron apuntes y no hay.
- Divisa por defecto `PRAXIS_HOLDED_CURRENCY` (`EUR`).
- Si no hay conector activo → `connector_not_connected`. API key inválida → `connector_auth_expired`; permisos insuficientes → `permission_denied`; saturación → `rate_limited`; resto de errores HTTP o JSON inválido → `provider_unavailable`.
- No es un informe fiscal: no valida equilibrio entre cuentas ni aplica criterios de reconocimiento.

## 3. Contrato Pydantic

```python
from datetime import date
from decimal import Decimal
from pydantic import BaseModel, Field, model_validator

class AccountingSnapshotInput(BaseModel):
    date_from: date
    date_to: date
    account_number: int | None = Field(default=None, ge=1, le=9999999999)
    include_entries: bool = True

    @model_validator(mode="after")
    def rango(self):
        if self.date_to < self.date_from:
            raise ValueError("date_to no puede ser anterior a date_from")
        return self

class AccountingAccount(BaseModel):
    number: int
    name: str
    group: str | None
    debit: Decimal
    credit: Decimal
    balance: Decimal

class LedgerEntry(BaseModel):
    entry_id: str
    entry_number: int
    line: int
    date: date
    description: str
    account: int
    debit: Decimal
    credit: Decimal

class AccountingSnapshotOutput(BaseModel):
    period_start: date
    period_end: date
    currency: str
    accounts: list[AccountingAccount]
    entries: list[LedgerEntry]
    account_count: int
    entry_count: int
    total_debit: Decimal
    total_credit: Decimal
    net_balance: Decimal
    has_more: bool
```

## 4. Matriz de casos

| Caso | Entrada | Resultado |
|---|---|---|
| Periodo con apuntes | noviembre 2026 | 3 cuentas y 5 apuntes de 2 páginas |
| Filtro por cuenta | `account_number=4300` | solo apuntes de esa cuenta |
| Sin apuntes | `include_entries=false` | 3 cuentas, 0 apuntes |
| Sin cuentas | respuesta vacía | aviso `no_accounts` |
| Paginación incompleta | `has_more=true` | aviso `pagination_incomplete` |
| Rango invertido | `date_from>date_to` | error `invalid_params` |
| Sin conector | entorno sin `PRAXIS_ACCOUNTING_ADAPTER` | error `connector_not_connected` |
| API key inválida | HTTP 401 de Holded | error `connector_auth_expired` |
| Sin permisos | HTTP 403 de Holded | error `permission_denied` |
| Saturación | HTTP 429 de Holded | error `rate_limited` |

## 5. Golden cases

Datos de prueba: `holded-accounting-accounts.json`, `holded-ledger-page-1.json` y `holded-ledger-page-2.json` en `tests/fixtures/`.

```json
{
  "input": {
    "date_from": "2026-11-01",
    "date_to": "2026-11-30",
    "include_entries": true
  },
  "output": {
    "account_count": 3,
    "entry_count": 5,
    "total_debit": "2000.00",
    "total_credit": "1700.00",
    "net_balance": "300.00",
    "has_more": false
  }
}
```

## 6. Decisiones

- **Implementado:** paginación con `cursor` y límite `limit=200`.
- **Implementado:** `include_entries=false` evita la llamada a `/api/v2/ledger-entries`.
- **Implementado:** metadatos `source=holded`, `source_type=connector`, `result_type=connector_data` e `is_estimated=false`.
- **Pendiente:** mapear códigos de cuenta Holded a planes contables PYME y conciliación bancaria.
