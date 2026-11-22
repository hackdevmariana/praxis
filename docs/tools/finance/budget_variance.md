---
estado: v2
version: 0.1.0
tool: finance.budget_variance
---

# `finance.budget_variance` — Desviación presupuesto vs. real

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

Compara importes planificados y reales aportados por el llamador, por línea y en total.

- `variance = actual − planned`.
- `direction` es `over` si `variance > 0`, `under` si `variance < 0` y `on_track` si es `0`.
- `variance_pct = variance / planned × 100` cuando `planned ≠ 0`; en caso contrario es `null`.
- `planned_total`, `actual_total` y `variance_total` son sumas de importes ya redondeados.
- `variance_total_pct = variance_total / planned_total × 100` cuando `planned_total ≠ 0`.
- Los recuentos `count_over_budget`, `count_under_budget` y `count_on_track` suman el número de líneas.
- Importes y porcentajes usan 2 decimales con `ROUND_HALF_UP`.
- Si algún `planned=0` o `planned_total=0`, se añade una única vez el warning `undefined_ratio`.
- `is_estimated=true`: los datos son aportados y no constituyen un presupuesto auditado.

Reglas:

- `lines` tiene entre 1 y 500 elementos.
- `planned` y `actual` son `≥ 0`.
- Cada línea debe incluir al menos una etiqueta entre `department`, `category` o `item`.
- No se consulta ningún sistema contable; no persiste datos.

## 3. Contrato Pydantic

```python
from decimal import Decimal
from pydantic import BaseModel, Field, model_validator

class BudgetLineInput(BaseModel):
    department: str | None = Field(default=None, min_length=1, max_length=100)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    item: str | None = Field(default=None, min_length=1, max_length=100)
    planned: Decimal = Field(ge=0)
    actual: Decimal = Field(ge=0)

    @model_validator(mode="after")
    def has_label(self) -> "BudgetLineInput":
        if not any((self.department, self.category, self.item)):
            raise ValueError("Debe indicar department, category o item")
        return self

class BudgetVarianceInput(BaseModel):
    lines: list[BudgetLineInput] = Field(min_length=1, max_length=500)
    currency: str = Field(default="EUR", min_length=3, max_length=3)

class BudgetLineOutput(BaseModel):
    index: int
    department: str | None
    category: str | None
    item: str | None
    planned: Decimal
    actual: Decimal
    variance: Decimal
    variance_pct: Decimal | None
    direction: str

class BudgetVarianceOutput(BaseModel):
    lines: list[BudgetLineOutput]
    planned_total: Decimal
    actual_total: Decimal
    variance_total: Decimal
    variance_total_pct: Decimal | None
    count_over_budget: int
    count_under_budget: int
    count_on_track: int
    currency: str
```

## 4. Matriz de casos

| Caso | Entrada | Resultado |
|---|---|---|
| Caso base | Alquiler `1000→1200`, nóminas `5000→4800`, marketing `500→0` | Totales `6500/6000/-500`, pct `-7.69`; recuentos `1/2/0` |
| Todo igual | `100→100` | `variance=0`, `direction=on_track`, `variance_pct=0` |
| Planificada cero | `0→50` | Porcentaje `null`, warning `undefined_ratio` |
| Sin etiqueta | línea sin `department`, `category` ni `item` | error `invalid_params` |
| Líneas vacías | `lines=[]` | error `invalid_params` |
| Importe negativo | `planned=-1` | error `invalid_params` |

Golden case:

```json
{
  "lines": [
    { "category": "Gastos", "item": "Alquiler", "planned": "1000", "actual": "1200" },
    { "category": "Gastos", "item": "Nóminas", "planned": "5000", "actual": "4800" },
    { "category": "Gastos", "item": "Marketing", "planned": "500", "actual": "0" }
  ]
}
```

```json
{
  "planned_total": "6500.00",
  "actual_total": "6000.00",
  "variance_total": "-500.00",
  "variance_total_pct": "-7.69",
  "count_over_budget": 1,
  "count_under_budget": 2,
  "count_on_track": 0,
  "currency": "EUR"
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

- Consume datos de presupuesto y contabilidad aportados por el tenant o por el agente.
- Puede alimentar `finance.kpi_status` con KPIs derivados del desviación.
- No consulta `currency.convert`: todos los importes deben venir ya en `currency`.

## 7. Errores y avisos

| Código | Tipo | Condición |
|---|---|---|
| `invalid_params` | error | Líneas vacías, importes negativos o línea sin etiqueta |
| `undefined_ratio` | aviso | Algún `planned=0` o `planned_total=0` |

## 8. Decisiones pendientes

- Implementado: desviación con signo positivo = sobrepresupuesto, porcentajes nulos sin denominador y aviso único `undefined_ratio`.
- Pendiente: conectores contables para cargar presupuesto y real desde el tenant; decisión de producto.
- Pendiente: tolerancias por categoría para clasificar desviaciones menores como `on_track`; decisión de negocio.
- Pendiente: agrupación jerárquica por departamento/categoría con presupuestos anidados; decisión de producto.
