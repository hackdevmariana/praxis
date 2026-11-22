---
estado: v2
version: 0.1.0
tool: finance.invoice_aging
---

# `finance.invoice_aging` — Antigüedad de facturas pendientes

## 1. Metadatos

| Campo | Valor |
|---|---|
| Permisos | `finance.read` |
| Clasificación | `business` |
| read_only | true |
| idempotent | true |
| requires_confirmation | false |
| Provider | determinista |
| Caché | n/a |
| Perfiles | `praxis-biz` |

## 2. Semántica exacta

Clasifica facturas aportadas según su estado de cobro a una fecha de referencia.

- Una factura se considera pagada solo si `paid_date ≤ reference_date`.
- Una factura no pagada está vencida si `due_date < reference_date`.
- `days_overdue = (reference_date − due_date).days`.
- Buckets, en este orden fijo:
  - `current`: `days_overdue ≤ 0`.
  - `1-30`: `1 ≤ days_overdue ≤ 30`.
  - `31-60`: `31 ≤ days_overdue ≤ 60`.
  - `61-90`: `61 ≤ days_overdue ≤ 90`.
  - `90+`: `days_overdue ≥ 91`.
- Solo las facturas no pagadas entran en los buckets.
- `overdue_pct = overdue_total / outstanding_total × 100` si hay importe pendiente; si no, `null`.
- `total_invoiced` suma todas las facturas aportadas, pagadas o no.
- `dso_estimate = outstanding_total / total_invoiced × period_days` si `total_invoiced > 0`; si no, `null`.
- Importes y porcentajes usan 2 decimales con `ROUND_HALF_UP`.

Reglas:

- `invoices` tiene entre 1 y 500 elementos y `invoice_id` es único.
- `amount ≥ 0`, `due_date ≥ issue_date` y `paid_date ≥ issue_date` si se aporta.
- `reference_date` por defecto es la fecha actual en `Europe/Madrid`.
- `period_days` está entre 30 y 366, por defecto 365.
- Avisos: `no_outstanding_invoices` si no hay pendientes; `undefined_ratio` si `total_invoiced=0`.
- No persiste facturas ni consulta un sistema contable.

## 3. Contrato Pydantic

```python
from datetime import date
from decimal import Decimal
from pydantic import BaseModel, Field, model_validator

from app.clock import today

class InvoiceItem(BaseModel):
    invoice_id: str = Field(min_length=1, max_length=64)
    amount: Decimal = Field(ge=0)
    issue_date: date
    due_date: date
    paid_date: date | None = None

    @model_validator(mode="after")
    def validate_dates(self) -> "InvoiceItem":
        if self.due_date < self.issue_date:
            raise ValueError("due_date no puede ser anterior a issue_date")
        if self.paid_date is not None and self.paid_date < self.issue_date:
            raise ValueError("paid_date no puede ser anterior a issue_date")
        return self

class InvoiceAgingInput(BaseModel):
    invoices: list[InvoiceItem] = Field(min_length=1, max_length=500)
    reference_date: date = Field(default_factory=today)
    period_days: int = Field(default=365, ge=30, le=366)
    currency: str = Field(default="EUR", min_length=3, max_length=3)

    @model_validator(mode="after")
    def unique_invoice_ids(self) -> "InvoiceAgingInput":
        ids = [invoice.invoice_id for invoice in self.invoices]
        if len(ids) != len(set(ids)):
            raise ValueError("Los invoice_id deben ser únicos")
        return self

class AgingBucket(BaseModel):
    label: str
    count: int
    total: Decimal

class InvoiceAgingOutput(BaseModel):
    buckets: list[AgingBucket]
    outstanding_count: int
    outstanding_total: Decimal
    overdue_count: int
    overdue_total: Decimal
    overdue_pct: Decimal | None
    paid_count: int
    paid_total: Decimal
    total_invoiced: Decimal
    dso_estimate: Decimal | None
    reference_date: date
    currency: str
```

## 4. Matriz de casos

| Caso | Entrada | Resultado |
|---|---|---|
| Caso base | 4 pendientes, 1 pagada, vencimientos repartidos | buckets `1000/2000/0/3000/500`, outstanding `6500`, DSO `343.84` |
| Todo pagado | `paid_date = reference_date` | aviso `no_outstanding_invoices`, buckets a cero |
| Pago futuro | `paid_date > reference_date` | cuenta como pendiente y vencida si corresponde |
| Importes cero | facturas de `0` | aviso `undefined_ratio`, DSO `null` |
| Vencimiento anterior a emisión | `due_date < issue_date` | error `invalid_params` |
| IDs duplicados | dos facturas con el mismo `invoice_id` | error `invalid_params` |
| Importe negativo | `amount=-1` | error `invalid_params` |

Golden case con `reference_date=2026-11-13`:

```json
{
  "invoices": [
    { "invoice_id": "A", "amount": "1000", "issue_date": "2026-11-01", "due_date": "2026-11-20" },
    { "invoice_id": "B", "amount": "2000", "issue_date": "2026-09-15", "due_date": "2026-10-15" },
    { "invoice_id": "C", "amount": "3000", "issue_date": "2026-07-15", "due_date": "2026-09-01" },
    { "invoice_id": "D", "amount": "400", "issue_date": "2026-07-01", "due_date": "2026-08-01", "paid_date": "2026-09-01" },
    { "invoice_id": "E", "amount": "500", "issue_date": "2026-05-01", "due_date": "2026-07-01" }
  ]
}
```

```json
{
  "outstanding_total": "6500.00",
  "overdue_total": "5500.00",
  "overdue_pct": "84.62",
  "paid_total": "400.00",
  "total_invoiced": "6900.00",
  "dso_estimate": "343.84"
}
```

## 5. Metadatos de respuesta

```json
{
  "source": "user_input",
  "source_type": "user_input",
  "result_type": "analysis",
  "is_estimated": true,
  "confidence": 0.8,
  "currency": "EUR",
  "legal_disclaimer_required": true
}
```

## 6. Composiciones

- Complementa el DSO por saldo medio de `finance.business_kpi` con un DSO estimado por factura.
- Puede alimentar `finance.cashflow_13w` con vencimientos reales en una versión futura.
- Acepta facturas extraídas por `documents.extract_invoice`, normalizadas por el llamador.

## 7. Errores y avisos

| Código | Tipo | Condición |
|---|---|---|
| `invalid_params` | error | Fechas inconsistentes, ID duplicado, importe negativo o lista vacía |
| `no_outstanding_invoices` | aviso | Todas las facturas están pagadas a la fecha de referencia |
| `undefined_ratio` | aviso | `total_invoiced=0` |

## 8. Decisiones pendientes

- Implementado: buckets fijos, estado a fecha de referencia, pagos futuros no contabilizados y DSO sobre importe facturado.
- Pendiente: modelo `Invoice` persistente con RLS; requiere decisiones de ingesta y propiedad de datos.
- Pendiente: filtrado por cliente, divisa o tipo de factura; decisión de producto.
- Pendiente: conciliación con cobros bancarios; depende de conectores PSD2.
