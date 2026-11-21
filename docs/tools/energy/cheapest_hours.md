---
estado: v2
version: 0.1.0
tool: energy.cheapest_hours
---

# `energy.cheapest_hours` — Horas más baratas

## 1. Metadatos

| Campo | Valor |
|---|---|
| Permisos | `energy.read` |
| Clasificación | `public` |
| read_only | true |
| idempotent | true |
| requires_confirmation | false |
| Provider | ESIOS (vía `energy.pvpc_hourly`) |
| Caché | heredada de `energy.pvpc_hourly` |
| Perfiles | `praxis-biz`, `praxis-sim` |

## 2. Semántica exacta

Selecciona las `hours_needed` horas más baratas de un día según PVPC.

- `contiguous=true` (por defecto): busca la **ventana contigua** de `hours_needed` horas con menor precio medio (deslizante; empate → la más temprana).
- `contiguous=false`: elige las `hours_needed` horas individuales más baratas y las devuelve ordenadas cronológicamente (empate → la hora más temprana).
- `start_hour` es inclusivo y `end_hour` exclusivo (ventana de 4 horas que empieza a las 03:00 → `start_hour=3`, `end_hour=7`).
- `estimated_cost` se calcula si se aporta `consumption_kwh`, repartiendo el consumo **uniformemente** entre las horas seleccionadas: `cost = consumption_kwh × avg_price`.
- Los precios son EUR/kWh con 5 decimales; `estimated_cost` en EUR con 2 decimales. `avg_price` y `max_price` derivan de los precios ya redondeados a 5 decimales.
- Acepta `component` y `zone` de `energy.pvpc_hourly`, incluidos sus warnings y caché.
- Fechas sin datos o proveedor caído → mismos errores que `energy.pvpc_hourly`.

## 3. Contrato Pydantic

```python
from datetime import date
from decimal import Decimal
from pydantic import BaseModel, Field

class CheapestHoursInput(BaseModel):
    date: date
    hours_needed: int = Field(ge=1, le=24)
    zone: str = "peninsula"
    component: str = "total"
    contiguous: bool = True
    consumption_kwh: Decimal | None = Field(default=None, gt=0)

class SelectedHour(BaseModel):
    hour: int
    price_eur_kwh: Decimal

class CheapestHoursOutput(BaseModel):
    date: date
    hours_needed: int
    contiguous: bool
    start_hour: int
    end_hour: int
    selected_hours: list[SelectedHour]
    avg_price: Decimal
    max_price: Decimal
    estimated_cost: Decimal | None
```

## 4. Matriz de casos

Precios de referencia: los de `tests/fixtures/esios-pvpc-2026-11-13.json`, componente `total`, zona `peninsula`.

| Caso | Entrada | Resultado |
|---|---|---|
| Ventana de 4h | `hours_needed=4`, `contiguous=true` | 02:00–06:00, media 0.13701 |
| 4h sueltas | `contiguous=false` | h2,3,4,14; media 0.13294 |
| Ventana de 6h | `hours_needed=6`, contigua | 00:00–06:00, media 0.14296 |
| 6h sueltas | `contiguous=false` | h1,2,3,4,5,14; media 0.13819 |
| Coste con consumo | 4h contiguas + `consumption_kwh=10` | 1.37 EUR |
| Día completo | `hours_needed=24` | 24 horas, media 0.22423 |
| Fuera de rango | `hours_needed=25` | error `invalid_params` |
| Sin datos | fecha sin PVPC | error `data_not_available` |

## 5. Golden cases

```json
{
  "input": { "date": "2026-11-13", "hours_needed": 4, "contiguous": true, "consumption_kwh": "10" },
  "output": {
    "date": "2026-11-13",
    "hours_needed": 4,
    "contiguous": true,
    "start_hour": 2,
    "end_hour": 6,
    "selected_hours": [
      { "hour": 2, "price_eur_kwh": "0.13583" },
      { "hour": 3, "price_eur_kwh": "0.13267" },
      { "hour": 4, "price_eur_kwh": "0.13275" },
      { "hour": 5, "price_eur_kwh": "0.14677" }
    ],
    "avg_price": "0.13701",
    "max_price": "0.14677",
    "estimated_cost": "1.37"
  }
}
```

```json
{
  "input": { "date": "2026-11-13", "hours_needed": 6, "contiguous": true },
  "output": {
    "start_hour": 0,
    "end_hour": 6,
    "selected_hours": [
      { "hour": 0, "price_eur_kwh": "0.15911" },
      { "hour": 1, "price_eur_kwh": "0.15062" },
      { "hour": 2, "price_eur_kwh": "0.13583" },
      { "hour": 3, "price_eur_kwh": "0.13267" },
      { "hour": 4, "price_eur_kwh": "0.13275" },
      { "hour": 5, "price_eur_kwh": "0.14677" }
    ],
    "avg_price": "0.14296",
    "max_price": "0.15911",
    "estimated_cost": null
  }
}
```

```json
{
  "input": { "date": "2026-11-13", "hours_needed": 6, "contiguous": false },
  "output": {
    "selected_hours": [
      { "hour": 1, "price_eur_kwh": "0.15062" },
      { "hour": 2, "price_eur_kwh": "0.13583" },
      { "hour": 3, "price_eur_kwh": "0.13267" },
      { "hour": 4, "price_eur_kwh": "0.13275" },
      { "hour": 5, "price_eur_kwh": "0.14677" },
      { "hour": 14, "price_eur_kwh": "0.13051" }
    ],
    "avg_price": "0.13819",
    "max_price": "0.15062"
  }
}
```

## 6. Metadatos de respuesta

```json
{
  "source": "esios",
  "source_type": "external_api",
  "source_url": "https://api.esios.ree.es/archives/70/download_json",
  "retrieved_at": "<hora de la última captura vigente>",
  "valid_until": "<fin de vigencia de la caché>",
  "result_type": "calculation",
  "is_estimated": false,
  "currency": "EUR",
  "unit": "EUR/kWh",
  "timezone": "Europe/Madrid",
  "attribution": "ESIOS / Red Eléctrica de España",
  "warnings": [],
  "errors": []
}
```

`is_estimated` y `warnings` se heredan de `energy.pvpc_hourly` (por ejemplo, `provisional_prices` para mañana o `stale_data` ante un fallo del proveedor con caché previa).

## 7. Composiciones

- Usa `energy.pvpc_hourly`.
- Alimenta recomendaciones de carga (vehículo eléctrico, lavadoras, bombas de calor) y `energy.tariff_simulator`.
- `energy.self_consumption_payback` puede usar el precio medio de las horas seleccionadas.

## 8. Decisiones pendientes

- Pendiente: ventanas no contiguas agrupadas en bloques ("2 bloques de 2h"); decisión de producto.
- Pendiente: consumo no uniforme por hora (perfil horario del local) en v1.1; dataset.
- Pendiente: restricciones ("no antes de las 08:00", "máximo 2 bloques"); decisión de producto.
