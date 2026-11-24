---
estado: v2
version: 0.1.0
tool: sim.solar_investment
---

# `sim.solar_investment` — Inversión fotovoltaica con impacto de carbono

## 1. Metadatos

| Campo | Valor |
|---|---|
| Permisos | `sim.read`, `energy.read` |
| Clasificación | `business` |
| read_only | true |
| idempotent | true |
| requires_confirmation | false |
| Provider | determinista (pipeline sobre tools atómicas) |
| Caché | n/a |
| Perfiles | `praxis-sim` |

## 2. Semántica exacta

Pipeline versionada `sim.solar_investment@0.1.0` con dos pasos secuenciales:

1. `payback` → `sim.solar_payback`: recibe los parámetros financieros y de generación; `include_cashflows` se fija en `false`.
2. `carbon` → `energy.carbon_footprint`: recibe `electricity_kwh = outputs.payback.self_consumed_kwh`. Si se aporta `carbon_factor_kg_per_kwh`, se envía como `factor_overrides.electricity` y la tool atómica emite el aviso `custom_factors`.

La simulación no recalcula ninguna fórmula de las tools atómicas; solo compone sus entradas y salidas. Cada paso conserva `tool`, `tool_version`, `source`, `source_type`, `retrieved_at`, `result_type` y `warnings` en `steps`. Los avisos de todos los pasos se consolidan, sin duplicados, en `warnings`.

Resultados: se exponen `payback_years`, `npv`, `first_year_savings`, `annual_generation_kwh`, `self_consumed_kwh`, `exported_kwh` desde `payback`, y `avoided_kgco2e` desde `carbon.total_kgco2e`. Importes y energía a 2 decimales, como strings JSON.

Reglas:

- No se permiten fuentes externas: las dos tools de la pipeline son deterministas.
- `carbon_factor_kg_per_kwh` es opcional; si se omite se usa el factor por defecto de `energy.carbon_footprint` y no aparece `custom_factors`.
- Si falla un paso, el `ToolError` incorpora `details.pipeline` y `details.step` para identificar el origen exacto.
- `is_estimated=true`: no sustituye un estudio técnico ni un inventario de emisiones auditado.

## 3. Contrato Pydantic

```python
from decimal import Decimal

from pydantic import BaseModel, Field

class SolarInvestmentInput(BaseModel):
    annual_consumption_kwh: Decimal = Field(gt=0)
    pv_kwp: Decimal = Field(gt=0)
    capex: Decimal = Field(gt=0, decimal_places=2)
    self_consumption_ratio: Decimal = Field(default=Decimal("0.6"), ge=0, le=1)
    specific_yield_kwh_per_kwp: Decimal = Field(default=Decimal("1400"), gt=0)
    electricity_price_eur_kwh: Decimal = Field(default=Decimal("0.25"), ge=0, decimal_places=5)
    export_price_eur_kwh: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=5)
    degradation_pct: Decimal = Field(default=Decimal("0.5"), ge=0, le=5)
    years: int = Field(default=25, ge=1, le=40)
    discount_rate_pct: Decimal = Field(default=Decimal("3"), ge=0, le=20)
    carbon_factor_kg_per_kwh: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="EUR", min_length=3, max_length=3)

class StepTrace(BaseModel):
    step: str
    tool: str
    tool_version: str
    source: str | None = None
    source_type: str | None = None
    retrieved_at: str | None = None
    result_type: str | None = None
    warnings: list[str] = []

class CompositeResult(BaseModel):
    simulator: str
    version: str
    steps: list[StepTrace]
    warnings: list[str] = []

class SolarInvestmentOutput(CompositeResult):
    payback_years: Decimal
    npv: Decimal
    first_year_savings: Decimal
    annual_generation_kwh: Decimal
    self_consumed_kwh: Decimal
    exported_kwh: Decimal
    avoided_kgco2e: Decimal
    currency: str
```

## 4. Matriz de casos

| Caso | Entrada | Resultado |
|---|---|---|
| Caso base | 8.000 kWh, 10 kWp, capex 12.000 € | payback 4,86 años, VPN 29.801,35 €, CO2 1.200 kg |
| Factor personalizado | `carbon_factor_kg_per_kwh=0.2` | CO2 1.600 kg y aviso `custom_factors` |
| Excedentes a 0 € | `export_price_eur_kwh=0` | solo ahorra el autoconsumo |
| Sin retorno | horizonte corto | VPN y ahorro a `years` años |
| Capex inválido | `capex=0` | error `invalid_params` |
| Paso no disponible | `allowed_tools` sin `sim.solar_payback` | error con `details.step=payback` |

## 5. Golden cases

```json
{
  "input": {
    "annual_consumption_kwh": "8000",
    "pv_kwp": "10",
    "capex": "12000",
    "electricity_price_eur_kwh": "0.25",
    "export_price_eur_kwh": "0.08",
    "degradation_pct": "0.5",
    "years": 25,
    "discount_rate_pct": "3"
  },
  "output": {
    "simulator": "sim.solar_investment",
    "version": "0.1.0",
    "steps": [
      { "step": "payback", "tool": "sim.solar_payback", "tool_version": "0.1.0", "source": "deterministic", "source_type": "deterministic", "retrieved_at": "<now>", "result_type": "simulation", "warnings": [] },
      { "step": "carbon", "tool": "energy.carbon_footprint", "tool_version": "0.1.0", "source": "deterministic", "source_type": "deterministic", "retrieved_at": "<now>", "result_type": "calculation", "warnings": [] }
    ],
    "warnings": [],
    "payback_years": "4.86",
    "npv": "29801.35",
    "first_year_savings": "2480.00",
    "annual_generation_kwh": "14000.00",
    "self_consumed_kwh": "8000.00",
    "exported_kwh": "6000.00",
    "avoided_kgco2e": "1200.00",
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
  "pipeline": "sim.solar_investment",
  "pipeline_version": "0.1.0",
  "step_count": 2
}
```

## 7. Composiciones

- Compone `sim.solar_payback` y `energy.carbon_footprint` sin duplicar lógica.
- Puede alimentar `finance.business_kpi` con el ahorro energético anual.
- Para escenarios horarios, usar primero `energy.self_consumption_payback` y `energy.cheapest_hours`.

## 8. Decisiones pendientes

- Implementado: motor declarativo en `app/sim/`, traza por paso, consolidación de avisos y errores con `pipeline`/`step`.
- Implementado: factor de carbono opcional; el factor por defecto no genera aviso.
- Pendiente: curva horaria de consumo y precios PVPC en la pipeline.
- Pendiente: financiación, inflación y fiscalidad (IVA, IBI, deducciones).
- Pendiente: baterías y carga de vehículo eléctrico; decisión de producto.
