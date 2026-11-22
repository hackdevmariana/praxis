---
estado: v2
version: 0.1.0
tool: finance.factoring_simulation
---

# `finance.factoring_simulation` — Simulación de factoring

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

Simula la cesión de una factura con anticipo, reserva y coste.

- `months_billed = ceil(term_days / 30)`.
- `advance_amount = invoice_amount × advance_pct / 100`.
- `fee_amount = invoice_amount × fee_pct / 100`: la comisión se aplica al importe total de la factura.
- `monthly_fee_total = monthly_fee × months_billed`.
- `total_cost = fee_amount + monthly_fee_total`.
- `day0_proceeds = advance_amount − fee_amount`.
- `reserve_amount = invoice_amount − advance_amount`.
- `final_proceeds = invoice_amount − total_cost`.
- `cost_pct = total_cost / invoice_amount × 100`.
- `effective_annual_cost_pct = cost_pct × 365 / term_days`.

Reglas:

- `invoice_amount > 0`; `advance_pct ∈ (0, 100]`; `fee_pct ∈ [0, 100]`.
- `term_days ∈ [1, 365]`; `monthly_fee ≥ 0`.
- Importes y porcentajes usan 2 decimales con `ROUND_HALF_UP`.
- `recourse=true` solo genera un aviso: no se modela el precio del riesgo.
- Avisos, en este orden: `fee_exceeds_advance`, `high_effective_cost` si el coste anualizado supera el 20%, `recourse_flagged`.
- No persiste datos, no contacta con entidades financieras y no constituye una oferta vinculante.

## 3. Contrato Pydantic

```python
from decimal import Decimal
from pydantic import BaseModel, Field

class FactoringSimulationInput(BaseModel):
    invoice_amount: Decimal = Field(gt=0)
    advance_pct: Decimal = Field(gt=0, le=100)
    fee_pct: Decimal = Field(ge=0, le=100)
    term_days: int = Field(ge=1, le=365)
    monthly_fee: Decimal = Field(default=Decimal("0"), ge=0)
    recourse: bool = False
    currency: str = Field(default="EUR", min_length=3, max_length=3)

class FactoringSimulationOutput(BaseModel):
    invoice_amount: Decimal
    advance_pct: Decimal
    fee_pct: Decimal
    term_days: int
    months_billed: int
    advance_amount: Decimal
    fee_amount: Decimal
    monthly_fee_total: Decimal
    total_cost: Decimal
    day0_proceeds: Decimal
    reserve_amount: Decimal
    final_proceeds: Decimal
    cost_pct: Decimal
    effective_annual_cost_pct: Decimal
    recourse: bool
    currency: str
```

## 4. Matriz de casos

| Caso | Entrada | Resultado |
|---|---|---|
| Caso base | `10000`, anticipo `80%`, comisión `2%`, 60 días, `10/mes` | day0 `7800`, reserva `2000`, coste `220`, final `9780`, anual `13.38%` |
| Sin cuota mensual | `1000`, `50%`, `10%`, 30 días | day0 `400`, reserva `500`, final `900`, anual `12.17%` |
| Coste elevado | comisión `10%`, 30 días | aviso `high_effective_cost` |
| Con recurso | `recourse=true` | aviso `recourse_flagged` |
| Comisión superior al anticipo | anticipo `10%`, comisión `20%` | aviso `fee_exceeds_advance`, day0 negativo |
| Importe cero | `invoice_amount=0` | error `invalid_params` |
| Plazo fuera de rango | `term_days=0` | error `invalid_params` |

Golden case:

```json
{
  "invoice_amount": "10000",
  "advance_pct": "80",
  "fee_pct": "2",
  "term_days": 60,
  "monthly_fee": "10"
}
```

```json
{
  "months_billed": 2,
  "advance_amount": "8000.00",
  "fee_amount": "200.00",
  "monthly_fee_total": "20.00",
  "total_cost": "220.00",
  "day0_proceeds": "7800.00",
  "reserve_amount": "2000.00",
  "final_proceeds": "9780.00",
  "cost_pct": "2.20",
  "effective_annual_cost_pct": "13.38"
}
```

## 5. Metadatos de respuesta

```json
{
  "source": "user_input",
  "source_type": "user_input",
  "result_type": "calculation",
  "is_estimated": true,
  "confidence": 0.8,
  "currency": "EUR",
  "legal_disclaimer_required": true
}
```

## 6. Composiciones

- Complementa `finance.cashflow_13w` con liquidez inmediata procedente de una cesión.
- Puede usar importes de `finance.invoice_aging` o `documents.extract_invoice` aportados por el llamador.
- No usa `currency.convert`: la factura y la simulación usan la misma `currency`.

## 7. Errores y avisos

| Código | Tipo | Condición |
|---|---|---|
| `invalid_params` | error | Importe o anticipo no positivos, porcentajes fuera de rango o plazo inválido |
| `fee_exceeds_advance` | aviso | `day0_proceeds < 0` |
| `high_effective_cost` | aviso | `effective_annual_cost_pct > 20` |
| `recourse_flagged` | aviso | `recourse=true` |

## 8. Decisiones pendientes

- Implementado: comisión sobre importe total, cuota mensual por meses iniciados, coste anualizado y avisos deterministas.
- Pendiente: comparador entre entidades financieras; requiere condiciones reales y fuente verificable.
- Pendiente: modelo de recurso con impacto en pérdida esperada; decisión de producto.
- Pendiente: fiscalidad e impacto contable de la cesión; validación legal.
