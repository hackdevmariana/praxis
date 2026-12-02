---
estado: MVP
version: 0.1.0
---

# APIs externas

Cada proveedor externo se describe con una **ficha declarativa** (bloque YAML en este documento): autenticación, límites, caché, fallback, términos de servicio y política de redistribución. La ficha es el contrato de referencia; el código mantiene sus constantes y políticas sincronizadas con ella.

## Reglas generales

- **Claves por instalación.** Cada despliegue usa sus propias claves en `.env`; nunca se incluyen claves en el repositorio.
- **Redistribución.** Si un proveedor no permite redistribuir datos, PRAXIS no los cachea de forma compartida entre tenants ni los reexpone fuera de la ejecución.
- **Fallback.** Todo proveedor crítico declara `fallback_providers`. Si falla, se intenta el siguiente y se marca `metadata.warnings`.
- **Circuit breaker.** Tras N fallos, el proveedor pasa a `open` y se sirve caché o fallback; recuperación en `half_open`.
- **Caché por `valid_until`.** La caché se invalida por vigencia, no por tiempo fijo arbitrario.
- **Atribución.** Si `attribution_required`, el texto de atribución viaja en `metadata.attribution`.

## MVP

### Open-Meteo (meteorología)

```yaml
provider_id: open_meteo
display_name: "Open-Meteo"
base_url: "https://api.open-meteo.com/v1"
authentication: none
terms_of_service: "https://open-meteo.com/en/terms"
license: "CC BY 4.0"
redistribution_allowed: true
redistribution_conditions: "Con atribución"
commercial_use_allowed: true
rate_limits:
  free: "10.000 peticiones/día"
availability_target: "99.5%"
availability_status_page: "https://status.open-meteo.com"
fallback_providers: ["aemet"]
cache_policy:
  current: "5min"
  forecast: "30min"
  historical: "6h"
attribution_required: true
attribution_text: "Weather data by Open-Meteo (https://open-meteo.com)"
personal_data_collected: false
personal_data_note: "Solo coordenadas, sin PII"
circuit_breaker:
  failure_threshold: 5
  recovery_timeout_seconds: 60
  half_open_max_calls: 3
```

Devuelve en una sola consulta temperatura, sensación térmica, probabilidad de lluvia, precipitación, viento, humedad, radiación solar, nubosidad e índice UV.

### BCE — tipos de cambio

```yaml
provider_id: ecb
display_name: "Banco Central Europeo"
base_url: "https://data-api.ecb.europa.eu"
authentication: none
terms_of_service: "https://www.ecb.europa.eu/services/using-our-site/html/index.en.html"
license: "Uso público con atribución"
redistribution_allowed: true
rate_limits:
  free: "Uso razonable"
fallback_providers: []
cache_policy:
  daily_rates: "12h"
attribution_required: true
attribution_text: "Tipos de cambio de referencia del BCE"
personal_data_collected: false
circuit_breaker:
  failure_threshold: 5
  recovery_timeout_seconds: 120
  half_open_max_calls: 2
notes: |
  Cubre monedas fiduciarias de referencia. BTC y otras criptomonedas
  no están cubiertas y quedan fuera de v1.
```

### CartoCiudad (geocoding)

```yaml
provider_id: cartociudad
display_name: "CartoCiudad (IGN)"
base_url: "https://www.cartociudad.es/geocoder/api"
authentication: none
terms_of_service: "https://www.cartociudad.es/portal/web/guest/condiciones-de-uso"
license: "Uso público"
redistribution_allowed: false
rate_limits:
  free: "Uso razonable, sin límite estricto de 1 req/s"
fallback_providers: ["nominatim"]
cache_policy:
  forward: "7d"
  reverse: "7d"
attribution_required: true
attribution_text: "Geocodificación: CartoCiudad (IGN)"
personal_data_collected: false
circuit_breaker:
  failure_threshold: 5
  recovery_timeout_seconds: 60
  half_open_max_calls: 3
notes: |
  Geocoder oficial español, preferido sobre Nominatim para direcciones
  de España. Nominatim se usa solo como fallback y respetando su
  política de 1 req/s y User-Agent identificable.
```

## Implementadas en v2

### ESIOS (REE) — PVPC horario

```yaml
provider_id: esios
display_name: "ESIOS (Red Eléctrica de España)"
base_url: "https://api.esios.ree.es"
endpoint: "/archives/70/download_json"
authentication: "opcional: x-api-key desde PRAXIS_ESIOS_API_KEY"
terms_of_service: "https://www.esios.ree.es"
license: "Datos públicos con atribución a REE"
redistribution_allowed: true
redistribution_conditions: "Con atribución"
commercial_use_allowed: true
fallback_providers: []
cache_policy:
  current: "30min"
  historical: "24h"
  stale_fallback: "7d con warning stale_data"
attribution_required: true
attribution_text: "ESIOS / Red Eléctrica de España"
personal_data_collected: false
circuit_breaker:
  failure_threshold: 5
  recovery_timeout_seconds: 120
  half_open_max_calls: 2
notes: |
  El archivo 70 es público y devuelve 24 filas con coma decimal. Las zonas
  peninsula/canarias/baleares usan la serie PCB y ceuta/melilla la serie CYM.
  Fecha posterior a mañana se rechaza sin petición HTTP; sin datos se devuelve
  data_not_available. Mañana se marca provisional hasta la publicación (~20:15).
```

### OMIE — subasta diaria

```yaml
provider_id: omie
display_name: "OMIE"
base_url: "https://www.omie.es"
endpoint: "/en/file-download"
authentication: none
terms_of_service: "https://www.omie.es"
license: "Información pública de subasta con atribución"
redistribution_allowed: true
redistribution_conditions: "Con atribución"
commercial_use_allowed: true
fallback_providers: []
cache_policy:
  current: "30min"
  historical: "24h"
  stale_fallback: "7d con warning stale_data"
attribution_required: true
attribution_text: "OMIE — Operador del Mercado Ibérico de Energía"
personal_data_collected: false
circuit_breaker:
  failure_threshold: 5
  recovery_timeout_seconds: 120
  half_open_max_calls: 2
notes: |
  Fichero marginalpdbc_AAAAMMDD.1: 96 periodos de 15 min, 92 en el cambio
  a horario de verano y 100 en el de invierno. Precios ES/PT en EUR/MWh
  convertidos a EUR/kWh. HTTP 404 se traduce a data_not_available.
  Formato: https://www.omie.es/sites/default/files/2026-09/formato_ficheros_inf_pub_138.pdf
```

### REGCON (MITES) — convenios colectivos

```yaml
provider_id: regcon
display_name: "REGCON (Registro de Convenios y Acuerdos Colectivos)"
base_url: null
endpoint: null
authentication: none
terms_of_service: "https://www.mites.gob.es"
license: "Datos públicos con atribución a MITES"
redistribution_allowed: true
redistribution_conditions: "Con atribución y versión del snapshot"
commercial_use_allowed: true
fallback_providers: []
cache_policy:
  current: "snapshot local versionado"
  historical: "snapshot local versionado"
  stale_fallback: "última tabla publicada con aviso outdated_agreement"
attribution_required: true
attribution_text: "REGCON / MITES"
personal_data_collected: false
notes: |
  `legal.collective_agreement` usa app/data/regcon_agreements.json (2026.1)
  con coincidencia exacta, prefijo CNAE y provincia con CNAE comodín.
  El scraping/actualización automática sigue pendiente.
```

### BORME / Registro Concursal — señales públicas de riesgo

```yaml
provider_id: borme_registro_concursal
display_name: "BORME y Registro Concursal"
base_url: null
endpoint: null
authentication: none
terms_of_service: "https://www.boe.es"
license: "Datos públicos con atribución"
redistribution_allowed: true
redistribution_conditions: "Con atribución y versión del snapshot"
commercial_use_allowed: true
fallback_providers: []
cache_policy:
  current: "snapshot local versionado (24 h lógicas)"
  historical: "snapshot local versionado"
  stale_fallback: "última señal publicada"
attribution_required: true
attribution_text: "BORME / Registro Concursal"
personal_data_collected: false
notes: |
  `legal.company_risk` usa app/data/company_risk_signals.json (2026.1)
  con señales y pesos documentados, CIF validado y matching por nombre
  como apoyo. La ingesta real y la base legal de morosidad siguen pendientes.
```



### BDNS (SNPSAP) — búsqueda de convocatorias

```yaml
provider_id: bdns
display_name: "Sistema Nacional de Publicidad de Subvenciones y Ayudas Públicas (BDNS)"
base_url: "https://infosubvenciones.es/bdnstrans"
endpoint: "/api/convocatorias/busqueda"
authentication: "ninguna"
terms_of_service: "https://www.infosubvenciones.es/bdnstrans/"
license: "Datos públicos de la Administración General del Estado"
redistribution_allowed: true
redistribution_conditions: "Con atribución a la BDNS/SNPSAP"
commercial_use_allowed: true
fallback_providers: []
cache_policy:
  default: "12h por clave canónica de parámetros"
attribution_required: true
attribution_text: "Sistema Nacional de Publicidad de Subvenciones y Ayudas Públicas (BDNS)"
personal_data_collected: false
circuit_breaker:
  failure_threshold: 5
  recovery_timeout_seconds: 120
  half_open_max_calls: 2
notes: |
  API REST pública JSON sin autenticación (Swagger SNPSAP 1.1.0). La tool mapea
  campos de forma defensiva; filtros cnae/provincia/importe se aplican localmente
  sobre ventana acotada (3 páginas × page_size, máx. 300 filas) con warning
  partial_results si la ventana se agota. dataset_version="snpsap-1.1.0".
```
## Backlog / v2

Fichas resumidas para herramientas previstas. Se completan al implementarlas.

| Proveedor | Datos | Auth | Límite / coste | Uso previsto | Estado |
|---|---|---|---|---|---|
| ESIOS (REE) | Precio horario PVPC, mix | Token opcional | Gratuito | `energy.pvpc_hourly`, `energy.cheapest_hours` | implementada (v2) |
| OMIE | Mercado mayorista | Descarga pública | Gratuito | `energy.omie` | implementada (v2) |
| INE | IPC, PIB, paro, salarios, CNAE | Ninguna | Gratuito | `macro.*` | v2 |
| Banco de España | Euríbor, tipos | Ninguna | Gratuito | `macro.euribor` | v2 |
| AEMET OpenData | Meteorología oficial | API key | Gratuito | Fallback clima | v2 |
| CNMC | Tarifas y peajes | Ninguna | Gratuito | Comparativa eléctrica | v2 |
| PVGIS (JRC) | Producción fotovoltaica | Ninguna | Gratuito | Simulador solar | v2 |
| Catastro (OVC) | Referencia ↔ dirección | Ninguna | Gratuito | Superficie, autoconsumo | v2 |
| BDNS (SNPSAP) | Convocatorias de subvenciones | Ninguna | Gratuito | `grants.search_bdns` | implementada (v2) |
| VIES | Validación NIF UE | Ninguna | Gratuito | Validación proveedores | v2 |
| BORME / Registro Concursal | Concursos, administradores | Scraping / pago | Limitado | `legal.company_risk` | dataset local implementado (v2); ingesta real pendiente |
| OSRM | Rutas y distancias | Ninguna | ~1 req/s (instancia pública) | `geo.route` | v2 |
| RDAP | WHOIS de dominios | Ninguna | Gratuito | Auditoría web | backlog |
| PageSpeed Insights | Rendimiento web | API key | Gratuito | Auditoría web | backlog |
| MIBGAS / ENTSOG | Gas natural | Varía | Gratuito / pago | Energía gas | backlog |
| REGCON (MITES) | Convenios colectivos | Scraping | Gratuito | `legal.collective_agreement` | dataset local implementado (v2); scraping pendiente |
| GoCardless (PSD2) | Movimientos bancarios `booked` | Bearer token sandbox | Tier gratuito | `finance.bank_transactions` | implementada (v2) |
| Holded | Plan de cuentas y apuntes contables | API key sandbox | Según plan | `finance.accounting_snapshot` | implementada (v2) |

## Gestión de errores y metadatos

Cuando un proveedor falla:

1. Se intenta `fallback_source_id`.
2. Si tampoco responde, se devuelve `success: false` con `metadata.errors` y `metadata.warnings`.
3. Nunca se inventan datos: si no hay dato vigente, la respuesta lo declara explícitamente.

Campos de metadatos obligatorios por respuesta externa:

- `source` (proveedor concreto, no genérico), `source_type`.
- `retrieved_at`, `valid_until`.
- `is_estimated`, `confidence` (si aplica).
- `unit`, `currency`, `timezone`.
- `attribution` (si el proveedor lo exige).
- `warnings`, `errors`.

Ver el contrato de respuesta en [`01-architecture.md`](01-architecture.md) y el modelo `DataSource` en [`05-data-models.md`](05-data-models.md).
