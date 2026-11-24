---
estado: v2
version: 0.1.0
tool: sim.hiring_decision
---

# `sim.hiring_decision` — Decisión de contratación con riesgo de indemnización

## 1. Metadatos

| Campo | Valor |
|---|---|
| Permisos | `sim.read`, `legal.read` |
| Clasificación | `business` |
| read_only | true |
| idempotent | true |
| requires_confirmation | false |
| Provider | determinista (pipeline sobre tools atómicas) |
| Caché | n/a |
| Perfiles | `praxis-sim` |

## 2. Semántica exacta

Pipeline versionada `sim.hiring_decision@0.1.0`:

1. `costs` → `sim.hiring_simulator`: recibe salario, plantilla, costes one-off, retorno opcional y rampa.
2. `severance` → `legal.severance_calc`: **solo** si `severance_start_date` y `severance_end_date` están presentes. Usa el salario bruto anual y `dismissal_type` de la entrada.

La simulación no recalcula las fórmulas de las tools atómicas; solo compone entradas y salidas. Cada paso conserva su traza en `steps` y los avisos se consolidan sin duplicados en `warnings`.

Resultados: `total_annual_employer_cost`, `first_year_total_cost`, `net_annual_impact` y `payback_months` desde `costs`; `severance_amount` desde `severance.amount`, o `null` si el paso se omite.

Reglas:

- `expected_annual_revenue_per_employee` y `gross_margin_pct` deben aportarse juntos (validación de entrada).
- Las fechas de indemnización deben aportarse juntas y `severance_end_date > severance_start_date`.
- Si no hay retorno, `net_annual_impact` y `payback_months` son `null`.
- Si falla un paso, el `ToolError` incorpora `details.pipeline` y `details.step`.
- `is_estimated=true`: no incluye convenios, bonificaciones ni asesoramiento laboral.

## 3. Contrato Pydantic

```python
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

class HiringDecisionInput(BaseModel):
    role_title: str = Field(min_length=1, max_length=120)
    headcount: int = Field(ge=1, le=100)
    gross_annual_salary: Decimal = Field(gt=0, decimal_places=2)
    employer_contribution_rate_pct: Decimal = Field(default=Decimal("31"), ge=0, le=60)
    recruitment_cost_per_hire: Decimal = Field(default=Decimal("0"), ge=0)
    training_cost_per_hire: Decimal = Field(default=Decimal("0"), ge=0)
    expected_annual_revenue_per_employee: Decimal | None = None
    gross_margin_pct: Decimal | None = Field(default=None, ge=0, le=100)
    ramp_up_months: int = Field(default=0, ge=0, le=12)
    severance_start_date: date | None = None
    severance_end_date: date | None = None
    dismissal_type: Literal["objective", "improper", "temporary"] = "objective"
    currency: str = Field(default="EUR", min_length=3, max_length=3)

    @model_validator(mode="after")
    def coherencia(self) -> "HiringDecisionInput":
        ...

class HiringDecisionOutput(CompositeResult):
    total_annual_employer_cost: Decimal
    first_year_total_cost: Decimal
    net_annual_impact: Decimal | None
    payback_months: Decimal | None
    severance_amount: Decimal | None
    currency: str
```

## 4. Matriz de casos

| Caso | Entrada | Resultado |
|---|---|---|
| Dos camareros con indemnización | 2 × 22.000 €, altas 1.100 €, fechas 2010-01-01 → 2026-01-01 | coste 57.640 €, indemnización 19.300,88 €, 2 pasos |
| Sin fechas | omitir ambas fechas | `severance_amount=null`, 1 paso |
| Sin retorno | omitir revenue y margin | impacto y payback `null` |
| Ramp-up | `ramp_up_months=3` | ingresos del primer año al 75 % |
| Despido improcedente | `dismissal_type=improper` | indemnización con tramo 12/02/2012 |
| Fechas incompletas | solo `severance_start_date` | error `invalid_params` |
| Paso no disponible | `allowed_tools` sin `sim.hiring_simulator` | error con `details.step=costs` |

## 5. Golden cases

```json
{
  "input": {
    "role_title": "Camarero/a",
    "headcount": 2,
    "gross_annual_salary": "22000",
    "recruitment_cost_per_hire": "800",
    "training_cost_per_hire": "300",
    "expected_annual_revenue_per_employee": "60000",
    "gross_margin_pct": "60",
    "severance_start_date": "2010-01-01",
    "severance_end_date": "2026-01-01"
  },
  "output": {
    "simulator": "sim.hiring_decision",
    "version": "0.1.0",
    "steps": [
      { "step": "costs", "tool": "sim.hiring_simulator", "tool_version": "0.1.0", "source": "deterministic", "source_type": "deterministic", "retrieved_at": "<now>", "result_type": "simulation", "warnings": [] },
      { "step": "severance", "tool": "legal.severance_calc", "tool_version": "0.1.0", "source": "deterministic", "source_type": "deterministic", "retrieved_at": "<now>", "result_type": "calculation", "warnings": [] }
    ],
    "warnings": [],
    "total_annual_employer_cost": "57640.00",
    "first_year_total_cost": "59840.00",
    "net_annual_impact": "14360.00",
    "payback_months": "3.68",
    "severance_amount": "19300.88",
    "currency": "EUR"
  }
}
```

## 6. Metadatos de respuesta

```json
{
  "source": "composite",
  "source_type": "composite",
  "retrieved_at": "<now>",
  "valid_until": null,
  "result_type": "simulation",
  "is_estimated": true,
  "confidence": 0.8,
  "currency": "EUR",
  "warnings": [],
  "errors": [],
  "legal_disclaimer_required": true,
  "pipeline": "sim.hiring_decision",
  "pipeline_version": "0.1.0",
  "step_count": 2
}
```

## 7. Composiciones

- Compone `sim.hiring_simulator` y `legal.severance_calc` sin duplicar lógica.
- Usa `legal.collective_agreement` para el salario de convenio antes de llamar a esta pipeline.
- Puede alimentar `finance.cashflow_13w` y `finance.break_even`.

## 8. Decisiones pendientes

- Implementado: motor declarativo en `app/sim/`, traza por paso, paso condicional y errores con `pipeline`/`step`.
- Implementado: `dismissal_type` acotado a los valores de `legal.severance_calc`.
- Pendiente: bonificaciones de cotización y contratos formativos; validación legal.
- Pendiente: absentismo, coste por hora efectiva y curva de rampa no lineal.
- Pendiente: comparación de escenarios (headcount × salario) en una sola llamada.
