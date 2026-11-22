---
estado: v2
version: 0.1.0
tool: finance.kpi_status
---

# `finance.kpi_status` — Semáforo de KPIs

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

Clasifica cada KPI aportado como `green`, `yellow`, `red` o `null`.

- Si se aportan los cuatro umbrales (`green_min`, `green_max`, `yellow_min`, `yellow_max`):
  - `green` si `green_min ≤ value ≤ green_max`.
  - `yellow` si `yellow_min ≤ value ≤ yellow_max`.
  - `red` en caso contrario.
- Si no hay umbrales pero hay `target`, se usa una banda del 10% de `abs(target)`:
  - `higher_is_better`: `green` si `value ≥ target`; `yellow` si `value ≥ target − 0.1 × abs(target)`; si no, `red`.
  - `lower_is_better`: `green` si `value ≤ target`; `yellow` si `value ≤ target + 0.1 × abs(target)`; si no, `red`.
  - Con `target=0` no hay banda amarilla: se clasifica directamente como `green` o `red`.
- Si no hay umbrales ni objetivo, `signal=null` y `threshold_source=null`.
- `threshold_source` indica `thresholds`, `target` o `null`.
- `gap_to_target` es positivo cuando el valor es mejor que el objetivo:
  - `higher_is_better`: `value − target`.
  - `lower_is_better`: `target − value`.
- `gap_pct = gap_to_target / abs(target) × 100` si `target ≠ 0`; si no, `null`.
- Importes y porcentajes usan 2 decimales con `ROUND_HALF_UP`.

Reglas:

- `kpis` tiene entre 1 y 100 elementos y los nombres son únicos.
- Los umbrales se aportan los cuatro o ninguno.
- `green_min ≤ green_max`, `yellow_min ≤ yellow_max` y los rangos no pueden solaparse.
- `direction` por defecto es `higher_is_better`.
- Avisos: `missing_threshold` si algún KPI queda sin clasificar; `undefined_ratio` si algún `target=0`.
- No persiste datos ni consulta fuentes externas.

## 3. Contrato Pydantic

```python
from decimal import Decimal
from enum import StrEnum
from pydantic import BaseModel, Field, model_validator

class KpiDirection(StrEnum):
    higher_is_better = "higher_is_better"
    lower_is_better = "lower_is_better"

class KpiStatusItemInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    value: Decimal
    target: Decimal | None = None
    direction: KpiDirection = KpiDirection.higher_is_better
    green_min: Decimal | None = None
    green_max: Decimal | None = None
    yellow_min: Decimal | None = None
    yellow_max: Decimal | None = None

    @model_validator(mode="after")
    def validate_thresholds(self) -> "KpiStatusItemInput":
        threshold_values = (
            self.green_min,
            self.green_max,
            self.yellow_min,
            self.yellow_max,
        )
        present = [value is not None for value in threshold_values]
        if any(present) and not all(present):
            raise ValueError("Los umbrales deben indicarse los cuatro o ninguno")
        if all(present):
            if self.green_min > self.green_max or self.yellow_min > self.yellow_max:
                raise ValueError("Los mínimos no pueden superar a los máximos")
            if not (self.green_max < self.yellow_min or self.yellow_max < self.green_min):
                raise ValueError("Los rangos green y yellow no pueden solaparse")
        return self

class KpiStatusInput(BaseModel):
    kpis: list[KpiStatusItemInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_names(self) -> "KpiStatusInput":
        names = [kpi.name for kpi in self.kpis]
        if len(names) != len(set(names)):
            raise ValueError("Los nombres de KPI deben ser únicos")
        return self

class KpiStatusItem(BaseModel):
    name: str
    value: Decimal
    target: Decimal | None
    direction: KpiDirection
    signal: str | None
    threshold_source: str | None
    gap_to_target: Decimal | None
    gap_pct: Decimal | None

class KpiStatusOutput(BaseModel):
    kpis: list[KpiStatusItem]
    green_count: int
    yellow_count: int
    red_count: int
    unclassified_count: int
```

## 4. Matriz de casos

| Caso | Entrada | Resultado |
|---|---|---|
| Objetivo superado | `value=12`, `target=10`, `higher` | `green`, gap `2`, pct `20` |
| Objetivo no alcanzado | `value=5`, `target=10`, `higher` | `red`, gap `-5`, pct `-50` |
| Banda amarilla | `value=55`, `target=50`, `lower` | `yellow`, gap `-5` |
| Umbrales explícitos | DSO `45`, green `0–40`, yellow `41–50` | `yellow`, source `thresholds` |
| Sin umbrales ni target | `value=1` | `signal=null`, aviso `missing_threshold` |
| Objetivo cero | `value=0`, `target=0`, `lower` | `green`, pct `null`, aviso `undefined_ratio` |
| Umbrales parciales | solo `green_min` | error `invalid_params` |
| Rangos solapados | green `0–10`, yellow `5–20` | error `invalid_params` |
| Nombres duplicados | dos KPIs con el mismo nombre | error `invalid_params` |

Golden case:

```json
{
  "kpis": [
    { "name": "revenue_growth", "value": "12", "target": "10" },
    {
      "name": "dso_days",
      "value": "45",
      "direction": "lower_is_better",
      "green_min": "0",
      "green_max": "40",
      "yellow_min": "41",
      "yellow_max": "50"
    },
    { "name": "margin_pct", "value": "18", "target": "20" },
    { "name": "defects", "value": "0", "target": "0", "direction": "lower_is_better" },
    { "name": "unknown", "value": "1" }
  ]
}
```

```json
{
  "green_count": 2,
  "yellow_count": 2,
  "red_count": 0,
  "unclassified_count": 1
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
  "legal_disclaimer_required": true
}
```

## 6. Composiciones

- Consume KPIs calculados por `finance.business_kpi`, `finance.ebitda` o `finance.budget_variance`.
- Puede usar umbrales por industria aportados por la capa de canal; no los persiste.
- No evalúa requisitos legales ni fiscales.

## 7. Errores y avisos

| Código | Tipo | Condición |
|---|---|---|
| `invalid_params` | error | Umbrales incompletos, rangos inválidos, nombres duplicados o lista vacía |
| `missing_threshold` | aviso | Algún KPI no tiene umbrales ni objetivo |
| `undefined_ratio` | aviso | Algún KPI con `target=0` |

## 8. Decisiones pendientes

- Implementado: umbrales explícitos con prioridad sobre objetivo, fallback del 10% con dirección del KPI y `gap` positivo cuando mejora el objetivo.
- Pendiente: tabla `KPIThreshold` por tenant/industria; decisión de producto.
- Pendiente: semáforos con histórico y tendencia; requiere serie temporal.
- Pendiente: umbrales regulatorios por sector; validación legal.
