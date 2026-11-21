---
estado: v2
version: 0.1.0
tool: energy.pvpc_hourly
---

# `energy.pvpc_hourly` — Precio horario PVPC

## 1. Metadatos

| Campo | Valor |
|---|---|
| Permisos | `energy.read` |
| Clasificación | `public` |
| read_only | true |
| idempotent | true |
| requires_confirmation | false |
| Provider | ESIOS (REE), endpoint público del archivo 70; token opcional |
| Caché | 30 min para hoy y mañana; 24 h para histórico |
| Perfiles | `praxis-biz`, `praxis-sim` |

## 2. Semántica exacta

Devuelve el precio horario del PVPC para un día y zona, usando el archivo público 70 de ESIOS (`download_json?locale=es&date=YYYY-MM-DD`, 24 filas con coma decimal).

- **Zonas:** `peninsula`, `canarias`, `baleares`, `ceuta`, `melilla`. Las tres primeras usan la serie `PCB` y `ceuta`/`melilla` la serie `CYM` (según la descripción ESIOS de las dos series del archivo 70).
- **Componente:** `total` = `PCB/1000` (o `CYM/1000`); `energy` = `(PCB − TEU*)/1000`, es decir, la energía y otros costes excluyendo peajes y cargos (`TEU`).
- **Disponibilidad:** hoy y días pasados; mañana solo tras la publicación (~20:15). Más allá de mañana → `invalid_params` sin llamar al proveedor. Sin datos para la fecha → `data_not_available`.
- **Fechas:** la zona horaria de referencia es `Europe/Madrid` (península, Baleares, Ceuta y Melilla) o `Atlantic/Canary` para Canarias; el campo `hour` es siempre 0–23 local, derivado de `Hora` (`00-01` … `23-24`).
- **Precios:** EUR/kWh con **5 decimales** (excepción documentada a la regla de 2 decimales para dinero, por la precisión del PVPC). Se redondea `ROUND_HALF_UP`.
- **Provisional:** los precios de mañana son provisionales → `is_estimated=true` y warning `provisional_prices`.
- **Caché caducada:** si ESIOS no responde pero hay dato previo del mismo día y zona, se sirve con warning `stale_data` y el `retrieved_at` original; nunca se inventan precios. Sin dato previo → `provider_unavailable`.
- **Token:** `PRAXIS_ESIOS_API_KEY` es opcional; si está definida se envía como cabecera `x-api-key`. El archivo 70 es público y devuelve lo mismo sin token.

## 3. Contrato Pydantic

```python
from datetime import date
from decimal import Decimal
from enum import StrEnum
from pydantic import BaseModel

class Zone(StrEnum):
    peninsula = "peninsula"
    canarias = "canarias"
    baleares = "baleares"
    ceuta = "ceuta"
    melilla = "melilla"

class Component(StrEnum):
    total = "total"
    energy = "energy"

class PvpcInput(BaseModel):
    date: date
    zone: Zone = Zone.peninsula
    component: Component = Component.total

class HourPrice(BaseModel):
    hour: int
    price_eur_kwh: Decimal

class PvpcOutput(BaseModel):
    date: date
    zone: Zone
    component: Component
    hours: list[HourPrice]
    min_price: Decimal
    min_hour: int
    max_price: Decimal
    max_hour: int
    avg_price: Decimal
```

## 4. Matriz de casos

| Caso | Entrada | Resultado |
|---|---|---|
| Día completo | `date=2026-11-13`, península, total | 24 precios, mín. 0.13051 (h14), máx. 0.40456 (h18), media 0.22423 |
| Solo energía | `component=energy` | h0 = 0.15582 (frente a 0.15911 de `total`) |
| Canarias | `zone=canarias` | 24 precios de la serie PCB, TZ `Atlantic/Canary` |
| Ceuta / Melilla | `zone=ceuta` | 24 precios de la serie CYM |
| Mañana provisional | fecha = mañana | `is_estimated=true`, warning `provisional_prices` |
| Fecha futura lejana | `date=hoy+3` | error `invalid_params`, sin petición HTTP |
| Sin datos | día sin publicación | error `data_not_available` |
| ESIOS caído con caché | 5xx + dato del día | warning `stale_data` |
| ESIOS caído sin caché | 5xx | error `provider_unavailable` |

## 5. Golden cases

Fixture real capturada del archivo 70: `tests/fixtures/esios-pvpc-2026-11-13.json`, servida con `respx`.

```json
{
  "input": { "date": "2026-11-13", "zone": "peninsula", "component": "total" },
  "output": {
    "date": "2026-11-13",
    "zone": "peninsula",
    "component": "total",
    "hours": [
      { "hour": 0, "price_eur_kwh": "0.15911" },
      { "hour": 1, "price_eur_kwh": "0.15062" },
      { "hour": 2, "price_eur_kwh": "0.13583" },
      { "hour": 3, "price_eur_kwh": "0.13267" },
      { "hour": 4, "price_eur_kwh": "0.13275" },
      { "hour": 5, "price_eur_kwh": "0.14677" },
      { "hour": 6, "price_eur_kwh": "0.18090" },
      { "hour": 7, "price_eur_kwh": "0.24068" },
      { "hour": 8, "price_eur_kwh": "0.27426" },
      { "hour": 9, "price_eur_kwh": "0.21378" },
      { "hour": 10, "price_eur_kwh": "0.22608" },
      { "hour": 11, "price_eur_kwh": "0.20206" },
      { "hour": 12, "price_eur_kwh": "0.19516" },
      { "hour": 13, "price_eur_kwh": "0.19488" },
      { "hour": 14, "price_eur_kwh": "0.13051" },
      { "hour": 15, "price_eur_kwh": "0.15849" },
      { "hour": 16, "price_eur_kwh": "0.22865" },
      { "hour": 17, "price_eur_kwh": "0.27980" },
      { "hour": 18, "price_eur_kwh": "0.40456" },
      { "hour": 19, "price_eur_kwh": "0.39317" },
      { "hour": 20, "price_eur_kwh": "0.37139" },
      { "hour": 21, "price_eur_kwh": "0.34904" },
      { "hour": 22, "price_eur_kwh": "0.24980" },
      { "hour": 23, "price_eur_kwh": "0.23053" }
    ],
    "min_price": "0.13051",
    "min_hour": 14,
    "max_price": "0.40456",
    "max_hour": 18,
    "avg_price": "0.22423"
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
  "result_type": "time_series",
  "is_estimated": false,
  "currency": "EUR",
  "unit": "EUR/kWh",
  "timezone": "Europe/Madrid",
  "attribution": "ESIOS / Red Eléctrica de España",
  "warnings": [],
  "errors": []
}
```

## 7. Composiciones

- Base de `energy.cheapest_hours` y `energy.tariff_simulator`.
- Alimenta `energy.self_consumption_payback` con el precio de la electricidad.
- Usada por `alerts.*` para avisar de picos de precio (v2).

## 8. Decisiones y pendientes

- Cerrado: `total = PCB/1000`; `energy = (PCB − TEU)/1000` (TCU = coste de producción y otros, sin peajes ni cargos).
- Cerrado: endpoint público del archivo 70 con token opcional; sin dependencia de permisos de API para el precio horario.
- Cerrado: `PCB` para península, Canarias y Baleares; `CYM` para Ceuta y Melilla. Si se dispone de token, contrastar con el indicador 1001 (geos 8741–8745).
- Pendiente: confirmar el tratamiento de festivos y cambios de hora (23/25 horas) en la serie; dataset.
