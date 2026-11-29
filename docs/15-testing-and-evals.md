---
estado: MVP
version: 0.1.0
---

# Testing y evaluaciones

## Pirámide de pruebas

| Nivel | Herramienta | Qué cubre |
|---|---|---|
| Unitario | `pytest` | Lógica determinista de cada tool |
| Propiedades | `Hypothesis` | Casos límite y aleatorios de cálculo |
| Integración | `pytest` + `testcontainers[postgres]` | RLS y migraciones (PostGIS/pgvector: objetivo) |
| Contrato externo | `respx` | APIs externas simuladas |
| Tiempo | `time-machine` | Fechas y zonas horarias |
| API | *(Objetivo)* `Schemathesis` | OpenAPI/MCP schemas; no configurado aún |
| UI/manual | — | Escenarios end-to-end del MVP |

## Golden tests por tool

Cada tool incluye, como mínimo:

1. **Caso feliz** con entrada/salida esperada exacta.
2. **Caso límite** (cero, negativos, redondeos, límites de unidad).
3. **Caso de error** (entrada inválida, proveedor caído, permiso insuficiente).

Estructura:

```txt
app/tools/finance/vat/
├── __init__.py
├── tool.py
└── schemas.py

tests/
├── test_finance_vat.py
├── test_rls_integration.py
└── ...  # suites centralizadas en tests/
```

Los golden tests se generan/validan junto a la definición `@tool` para evitar divergencia entre esquema y prueba.

## Propiedades e invariantes

Con `Hypothesis`:

- `finance.vat`: `base + vat == total` (con redondeo controlado).
- `finance.discounts`: aplicar y revertir recupera el importe original (dentro de tolerancia).
- `finance.loan_schedule`: suma de amortización == principal; último saldo == 0.
- `finance.business_kpi`: `ebit = gross_profit − opex`; `ebitda = ebit + D&A`.
- `finance.ebitda`: `ebit = ebitda − D&A`.
- `finance.break_even`: `break_even_units × price ≥ fixed_costs`; unidades objetivo ≥ unidades de equilibrio.
- `finance.cashflow_13w`: `end_balance = opening_balance + Σ(neto semanal)`; cierres negativos y warning coinciden.
- `datetime.business_days`: nunca cuenta festivos; simétrico salvo extremos.
- `units.convert`: convertir ida y vuelta recupera el valor (tolerancia).
- `energy.carbon_footprint`: scopes y fuentes suman exactamente el total; factores override solo sobre actividades conocidas.
- `energy.tariff_simulator`: ranking ordenado por coste, puestos consecutivos y ahorro contra la tarifa más cara.
- `energy.self_consumption_payback`: payback interpolado no anterior al simple con producción decreciente.
- `energy.pvpc_hourly`: 24 horas ordenadas, media acotada por el mínimo y el máximo, y coherencia entre componentes.
- `energy.cheapest_hours`: selección ordenada del tamaño pedido, ventana contigua de longitud exacta y coste igual a consumo × media.
- `energy.omie`: periodos consecutivos desde 1, 96 periodos en día normal y media acotada por los extremos.

Reglas de dinero:

- Todo importe se compara con `Decimal`.
- Los importes se serializan como string en la salida; no se usa `numpy-financial` en el MVP.

## Integración y RLS

Con `testcontainers` (PostgreSQL real):

- Un tenant **nunca** ve filas de otro (deny by default sin contexto `praxis.company_id`).
- Borrado GDPR por `company_id` elimina todas las filas tenant y anonimiza auditoría.
- Índices y restricciones del esquema implementado en migraciones `0001`/`0002`.
- PostGIS (proximidad) y pgvector (búsqueda híbrida): objetivo de fases posteriores.

## APIs externas

- `respx` simula Open-Meteo, BCE, CartoCiudad, ESIOS y OMIE con capturas reales en `tests/fixtures`.
- Se prueban: respuesta correcta, timeout, 429, 5xx, fallback, caché caducada con `stale_data` y circuit breaker.
- Nunca se hacen llamadas reales en CI.

## Evaluaciones de selección de tool (v2)

Con la capa de canal implementada en `channels/`:

- **Dataset**: `tests/fixtures/routing_phrases.json`, con frases en español para las siete intenciones de solo lectura configuradas (incluye `design.*`) y casos fuera de alcance.
- **Suites**: `tests/channels/test_router.py` (golden, clarificación, ambigüedad y determinismo con Hypothesis), `tests/channels/test_evals.py` (métricas), `tests/channels/test_semantic.py` (embedder falso, umbral, empate y fail-closed) y `tests/channels/test_fallback.py` (catálogo de solo lectura y sin ejecución).
- Métricas: accuracy de tool correcta, entidad extraída correcta y tasa de fallback al arnés.
- Umbrales actuales: golden 100 %, accuracy de tool ≥ 95 %, entidades ≥ 90 % y falsos positivos en tools efectivas = 0.
- Todas las intenciones configuradas son `read_only: true` y `requires_confirmation: false`; se valida en tests.
- La tasa de fallback se mide con `reason: "llm_fallback_required"`. El fallback se prueba sin descargar modelos ni hacer llamadas a LLM: los tests inyectan un embedder falso y comprueban que el catálogo excluye tools con efectos.

## Escenarios de aceptación del MVP

Los tres escenarios de [`02-mvp-scope.md`](02-mvp-scope.md#definición-de-hecho-del-mvp) se prueban de extremo a extremo vía MCP:

1. Hotel: consultar agenda + crear cita con confirmación.
2. Polígono/CEO: IVA + extracción de factura + comparación de ofertas.
3. Asociación: ahorro TPV, detector de subidas, registro de ahorros, renovaciones y pliego RFP; la alerta de renovación sigue cubierta por `alerts.contract_renewal`.

Cada escenario valida JSON de salida, metadatos completos y registro en `ToolExecutionLog`.

## Calidad de código

- `ruff` para lint/format.
- `pyright` en modo estricto.
- `pip-audit` para dependencias (automatizado en CI con `uv export --frozen` + `uvx pip-audit`).
- Cobertura objetivo: ≥ 90 % en lógica determinista; ≥ 80 % global.

## CI mínimo

```txt
uv sync --frozen
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run python scripts/check_markdown.py
uv run pytest -q --cov=app --cov=channels --cov-report=xml --cov-fail-under=80
uv run coverage report --include="app/tools/finance/*,app/tools/datetime/*,app/tools/units/*,app/tools/validate/*,app/tools/procurement/*,app/tools/energy/*,app/tools/legal/*,app/tools/sim/*,app/money.py,app/business_days.py,app/holidays.py,app/clock.py" --fail-under=90
uv run pytest -q -m integration   # testcontainers
```
