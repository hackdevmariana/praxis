---
estado: v2
version: 0.1.0
tool: finance.bank_transactions
---

# `finance.bank_transactions` — Movimientos bancarios de GoCardless

## 1. Metadatos

| Campo | Valor |
|---|---|
| Permisos | `finance.read` |
| Clasificación | `sensitive` |
| read_only | true |
| idempotent | true |
| requires_confirmation | false |
| Provider | GoCardless Bank Account Data (sandbox) |
| Caché | 5 min por `company_id`, cuenta y rango de fechas |
| Perfiles | `praxis-biz` |

## 2. Semántica exacta

Devuelve los movimientos **contabilizados** (`booked`) de una cuenta bancaria.

- `account_id` identifica la cuenta en GoCardless; es obligatorio.
- `date_from` y `date_to` son fechas `YYYY-MM-DD` opcionales; si `date_to < date_from` → `invalid_params`.
- `limit ∈ [1, 1000]`, por defecto `100`. El conector obtiene todas las páginas devueltas y la tool recorta la salida.
- Un importe positivo es `inflow`; uno negativo es `outflow`. Los totales usan valores absolutos y 2 decimales con `ROUND_HALF_UP`.
- `net_total = inflow_total − outflow_total`.
- Se ignoran los movimientos `pending`, reservas y pagos no contabilizados.
- La divisa se toma del primer movimiento; si no hay movimientos, de `PRAXIS_GOCARDLESS_CURRENCY` (`EUR` por defecto).
- Avisos: `no_movements` si no hay movimientos; `result_limit_applied` si se recortó la salida.
- Si no hay conector activo → `connector_not_connected`. Token caducado → `connector_auth_expired`; permisos insuficientes → `permission_denied`; saturación → `rate_limited`; resto de errores HTTP o JSON inválido → `provider_unavailable`.
- Los datos son sensibles: no se comparten entre tenants y la caché incluye `company_id` y `user_id` en la clave.

## 3. Contrato Pydantic

```python
from datetime import date
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, Field, model_validator

class BankTransactionsInput(BaseModel):
    account_id: str = Field(min_length=1, max_length=256)
    date_from: date | None = None
    date_to: date | None = None
    limit: int = Field(default=100, ge=1, le=1000)

    @model_validator(mode="after")
    def rango(self):
        if self.date_from and self.date_to and self.date_to < self.date_from:
            raise ValueError("date_to no puede ser anterior a date_from")
        return self

class BankTransaction(BaseModel):
    transaction_id: str
    booking_date: date
    value_date: date | None
    amount: Decimal
    currency: str
    description: str
    counterparty: str | None
    bank_code: str | None
    status: Literal["booked"] = "booked"

class BankTransactionsOutput(BaseModel):
    account_id: str
    currency: str
    transactions: list[BankTransaction]
    transaction_count: int
    inflow_count: int
    outflow_count: int
    inflow_total: Decimal
    outflow_total: Decimal
    net_total: Decimal
    last_updated: date | None
```

## 4. Matriz de casos

| Caso | Entrada | Resultado |
|---|---|---|
| Rango mensual | `account_id=account-1`, noviembre 2026 | 4 movimientos `booked` |
| Límite bajo | `limit=1` | 1 movimiento y aviso `result_limit_applied` |
| Sin movimientos | cuenta vacía | `transaction_count=0` y aviso `no_movements` |
| Pendiente ignorado | fixture con 1 `pending` | no aparece en la salida |
| Rango invertido | `date_from>date_to` | error `invalid_params` |
| Sin conector | entorno sin `PRAXIS_BANK_ADAPTER` | error `connector_not_connected` |
| Token caducado | HTTP 401 de GoCardless | error `connector_auth_expired` |
| Sin permisos | HTTP 403 de GoCardless | error `permission_denied` |
| Saturación | HTTP 429 de GoCardless | error `rate_limited` |
| Caída del proveedor | HTTP 503 de GoCardless | error `provider_unavailable` |

## 5. Golden cases

Datos de prueba: `tests/fixtures/gocardless-transactions.json`, servidos con `respx` en `tests/test_finance_bank_transactions.py`.

```json
{
  "input": {
    "account_id": "account-1",
    "date_from": "2026-11-01",
    "date_to": "2026-11-30"
  },
  "output": {
    "account_id": "account-1",
    "currency": "EUR",
    "transaction_count": 4,
    "inflow_count": 2,
    "outflow_count": 2,
    "inflow_total": "2800.00",
    "outflow_total": "1245.70",
    "net_total": "1554.30",
    "last_updated": "2026-11-20"
  }
}
```

## 6. Decisiones

- **Implementado:** solo movimientos `booked`; `pending` no entra en totales.
- **Implementado:** importes como `Decimal` en cadena, nunca `float`.
- **Implementado:** gobernanza de datos con metadatos `source`, `source_type=connector`, `result_type=connector_data` e `is_estimated=false`.
- **Pendiente:** OAuth completo de GoCardless (`POST /api/v2/token/new/`) y renovación automática de tokens.
