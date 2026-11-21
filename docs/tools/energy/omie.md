---
estado: v2
version: 0.1.0
tool: energy.omie
---

# `energy.omie` — Precio mayorista OMIE

## 1. Metadatos

| Campo | Valor |
|---|---|
| Permisos | `energy.read` |
| Clasificación | `public` |
| read_only | true |
| idempotent | true |
| requires_confirmation | false |
| Provider | OMIE (Operador del Mercado Ibérico de Energía), fichero público de subasta |
| Caché | 30 min para hoy y mañana; 24 h para histórico |
| Perfiles | `praxis-biz`, `praxis-sim` |

## 2. Semántica exacta

Devuelve el precio marginal de la subasta diaria de OMIE para un día y mercado (`es` o `pt`), en bloques de 15 minutos.

- **Fuente:** `https://www.omie.es/en/file-download?parents=marginalpdbc&filename=marginalpdbc_AAAAMMDD.1` (también disponible como `marginalpdbcpt_AAAAMMDD.1`, con los mismos valores en el fichero publicado). Formato `MARGINALPDBC;`, filas `AAAA;MM;DD;periodo;precioPT;precioES;` y pie `*`.
- **Zonas:** `es` usa `precioES`, `pt` usa `precioPT`. Ambos mercados comparten subasta y suelen coincidir; se expone el campo solicitado sin promediarlos.
- **Granularidad:** un punto por periodo de 15 min. `periodo` empieza en 1; `start_time` es el inicio del bloque como desplazamiento desde las 00:00 locales (`00:00`, `00:15`, …, `23:45` los días normales).
- **Cambios de hora:** el fichero tiene **96 periodos** los días normales, **92** en el cambio a horario de verano y **100** en el cambio a horario de invierno. `start_time` se calcula como `(periodo − 1) × 15` minutos desde las 00:00, por lo que en los días de 100 periodos los cuatro últimos son `24:00`–`24:45`; el tool no reasigna esos bloques a la hora repetida.
- **Unidades:** el fichero publica EUR/MWh; la respuesta expone EUR/kWh con **5 decimales** (`ROUND_HALF_UP`), coherente con el resto de tools de energía.
- **Disponibilidad:** hoy y días pasados; mañana tras la subasta (~13:00–14:00 CET). Fecha > mañana → `invalid_params` sin petición HTTP. Fichero no publicado (HTTP 404) → `data_not_available`. Respuesta inválida o 5xx sin caché → `provider_unavailable`.
- **Caché caducada:** si OMIE falla pero existe dato previo del mismo día y zona, se devuelve con warning `stale_data` y el `retrieved_at` original.
- **Provisional:** mañana se marca `is_estimated=true` con warning `provisional_prices` hasta el cierre de la subasta.

## 3. Contrato Pydantic

```python
from datetime import date
from decimal import Decimal
from enum import StrEnum
from pydantic import BaseModel

class MarketZone(StrEnum):
    es = "es"
    pt = "pt"

class OmieInput(BaseModel):
    date: date
    zone: MarketZone = MarketZone.es

class PeriodPrice(BaseModel):
    period: int
    start_time: str
    price_eur_kwh: Decimal

class OmieOutput(BaseModel):
    date: date
    zone: MarketZone
    periods: list[PeriodPrice]
    period_count: int
    min_price: Decimal
    min_period: int
    max_price: Decimal
    max_period: int
    avg_price: Decimal
```

## 4. Matriz de casos

| Caso | Entrada | Resultado |
|---|---|---|
| Día completo | `date=2026-11-13` | 96 periodos, mín. 0.11933 (p48), máx. 0.30000 (p76), media 0.18604 |
| Mercado PT | `zone=pt` | mismos precios que ES en el fichero de referencia |
| Mañana | fecha = mañana | `is_estimated=true`, warning `provisional_prices` |
| Fecha futura lejana | `date=hoy+3` | error `invalid_params`, sin petición HTTP |
| Subasta no publicada | HTTP 404 | error `data_not_available` |
| OMIE caído con caché | 5xx + dato del día | warning `stale_data` |
| OMIE caído sin caché | 5xx | error `provider_unavailable` |
| Cambio de hora | 2026-03-29 / 2026-10-25 | 92 / 100 periodos documentados en `period_count` |

## 5. Golden cases

Fixture real descargada de OMIE: `tests/fixtures/marginalpdbc_20261113.1`, servida con `respx`.

```json
{
  "input": { "date": "2026-11-13", "zone": "es" },
  "output": {
    "date": "2026-11-13",
    "zone": "es",
    "period_count": 96,
    "periods": [
      { "period": 1, "start_time": "00:00", "price_eur_kwh": "0.17488" },
      { "period": 2, "start_time": "00:15", "price_eur_kwh": "0.17268" },
      { "period": 3, "start_time": "00:30", "price_eur_kwh": "0.16500" },
      { "period": 4, "start_time": "00:45", "price_eur_kwh": "0.15952" }
    ],
    "min_price": "0.11933",
    "min_period": 48,
    "max_price": "0.30000",
    "max_period": 76,
    "avg_price": "0.18604"
  }
}
```

## 6. Metadatos de respuesta

```json
{
  "source": "omie",
  "source_type": "external_api",
  "source_url": "https://www.omie.es/en/file-download",
  "retrieved_at": "<hora de la última captura vigente>",
  "valid_until": "<fin de vigencia de la caché>",
  "result_type": "time_series",
  "is_estimated": false,
  "currency": "EUR",
  "unit": "EUR/kWh",
  "timezone": "Europe/Madrid",
  "attribution": "OMIE — Operador del Mercado Ibérico de Energía",
  "warnings": [],
  "errors": []
}
```

## 7. Composiciones

- Complementa `energy.pvpc_hourly` con el precio mayorista de referencia, sin incluir peajes ni cargos.
- Base de futuras comparativas PVPC vs. OMIE y de simulaciones de compra mayorista (v2).

## 8. Decisiones pendientes

- Pendiente: exponer el fichero `marginalpdbcpt_*.1` por separado si OMIE deja de publicar valores idénticos en ambos mercado.
- Pendiente: agregación horaria opcional para alinear con `energy.pvpc_hourly`; decisión de producto.
