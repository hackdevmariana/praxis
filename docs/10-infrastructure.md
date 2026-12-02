---
estado: MVP
version: 0.1.0
---

# Infraestructura

## Stack

| Capa | Tecnología |
|---|---|
| Lenguaje | Python 3.12+ |
| Backend | FastAPI, Pydantic v2 |
| MCP | SDK oficial `mcp` |
| Persistencia | PostgreSQL, SQLAlchemy 2, Alembic; `pgvector`/PostGIS *(objetivo de capas posteriores)* |
| Caché | *(Objetivo)* Redis (`cashews`); sin dependencia/uso en el MVP actual |
| Clientes HTTP | `httpx`; reintentos estandarizados con `stamina` *(objetivo)* |
| Tareas | *(Objetivo)* `arq`/Redis; hoy no hay worker (seeders por CLI, p. ej. `scripts/seed_demo.py`) |
| Servidor ASGI | `uvicorn[standard]`; `granian` *(objetivo producción)* |
| Config | Variables de entorno / `.env` leídas en código; `pydantic-settings` *(objetivo)* |
| Calidad | `uv`, `ruff`, `pyright`, `pytest` |
| Gateway v2 | `rapidfuzz`; `fastembed` opcional vía extra `gateway` para embeddings locales |
| Contenedores | Docker Compose (VPS) |

## Entornos

| Entorno | Uso | Datos |
|---|---|---|
| `local` | Desarrollo | Sin BD por defecto; PostgreSQL/testcontainers para integración, datos demo opcionales |
| `staging` | Validación | Datos sintéticos |
| `production` | Clientes | VPS por instalación, datos reales |

Cada instalación es independiente (self-hosted): sus claves, su base de datos, sus datos.

## Servicios (Docker Compose)

`Dockerfile` y `docker-compose.yml` están versionados en la raíz. El arranque local sigue funcionando sin BD ni contenedores (`uv run uvicorn app.main:app --reload`).

```txt
services:
  migrate    # one-shot: alembic upgrade head (usuario superuser, crea rol praxis_app)
  api        # FastAPI + MCP (uvicorn; granian objetivo)
  db         # PostgreSQL 16
  redis      # (preview/objetivo) caché y colas; la app aún no lo consume
  reverse    # (preview/objetivo) Caddy proxy; TLS en producción
  worker     # (objetivo) arq: seeders, alertas, sincronizaciones — no incluido
```

- **Volúmenes:** `db-data`, `redis-data`, `documents` (almacenamiento local de documentos, ADR-005).
- **Red:** `internal` (db/redis/api/migrate) y `edge` (api/reverse); solo `reverse` expone puertos en producción.
- **TLS:** obligatorio en producción; `reverse` usa Caddy y debe configurarse con dominio/certificados.
- **Migraciones:** el servicio `migrate` ejecuta `alembic upgrade head` antes de arrancar `api`; `api` conecta como `praxis_app` (no superusuario) para RLS.

```bash
docker compose up --build
# API: http://localhost:8000  |  /health  /readyz
```

## Configuración (`.env`)

Variables principales (nunca en git). La aplicación lee autenticación, `DATABASE_URL`, los flags de adaptadores reales y los ajustes opt-in del gateway; si no se activan, los providers permanecen no configurados, el gateway usa solo regex/fuzzy y las tools fallan cerrado. La guía de provisión por entorno (OAuth/Google, Tesseract, WeasyPrint, SMTP y otros secretos) está en [`18-secrets-and-binaries.md`](18-secrets-and-binaries.md).

```txt
PRAXIS_ENV=production
PRAXIS_SECRET_KEY=...
DATABASE_URL=postgresql+asyncpg://...
PRAXIS_DB_APP_PASSWORD=...   # rol no superusuario usado por la API
REDIS_URL=redis://...
# Autenticación (MVP)
PRAXIS_AUTH_REQUIRED=true
PRAXIS_JWT_SECRET=...
PRAXIS_JWT_ALGORITHM=HS256
PRAXIS_JWT_ISSUER=praxis
PRAXIS_JWT_AUDIENCE=praxis-mcp
PRAXIS_JWT_EXPIRES_MINUTES=30
PRAXIS_API_KEYS_FILE=/etc/praxis/api_keys.json

# Gateway v2 (opt-in; instalar con `uv sync --extra gateway`)
PRAXIS_ROUTING_SEMANTIC=fastembed
PRAXIS_ROUTING_EMBEDDING_MODEL=intfloat/multilingual-e5-small
PRAXIS_ROUTING_SEMANTIC_THRESHOLD=0.78
PRAXIS_ROUTING_SEMANTIC_TIE_MARGIN=0.02
PRAXIS_ROUTING_EMBEDDING_CACHE_DIR=/var/lib/praxis/embeddings
PRAXIS_GATEWAY_LLM_FALLBACK=delegated

# APIs externas (por instalación)
OPEN_METEO_BASE_URL=https://api.open-meteo.com/v1
CARTOCIUDAD_BASE_URL=https://www.cartociudad.es/geocoder/api

# Google Calendar (refresh token provisionado por instalación)
PRAXIS_CALENDAR_ADAPTER=google
PRAXIS_GOOGLE_ACCESS_TOKEN=...   # alternativa para cuentas de servicio
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
GOOGLE_REFRESH_TOKEN=...
GOOGLE_TOKEN_URL=https://oauth2.googleapis.com/token

# Banca y contabilidad (sandbox; credenciales por instalación)
PRAXIS_BANK_ADAPTER=gocardless
PRAXIS_GOCARDLESS_ACCESS_TOKEN=...
PRAXIS_GOCARDLESS_BASE_URL=https://bankaccountdata.gocardless.com
PRAXIS_GOCARDLESS_CURRENCY=EUR
PRAXIS_GOCARDLESS_TIMEOUT=10
PRAXIS_ACCOUNTING_ADAPTER=holded
PRAXIS_HOLDED_API_KEY=...
PRAXIS_HOLDED_BASE_URL=https://api.holded.com
PRAXIS_HOLDED_CURRENCY=EUR
PRAXIS_HOLDED_MAX_PAGES=10
PRAXIS_HOLDED_TIMEOUT=10

# Persistencia de integraciones
PRAXIS_EVENT_REPOSITORY=sql
PRAXIS_CONTRACT_REPOSITORY=sql
PRAXIS_ALERT_REPOSITORY=sql
PRAXIS_DESIGN_REPOSITORY=sql

# Documentos y OCR
PRAXIS_DOCUMENTS_ADAPTER=local
PRAXIS_DOCUMENTS_DIR=/var/lib/praxis/documents
PRAXIS_PDF_RENDERER=weasyprint
PRAXIS_OCR_ADAPTER=tesseract
PRAXIS_TESSERACT_LANGUAGES=spa+eng

# Avisos
PRAXIS_ALERT_NOTIFIER=smtp
SMTP_HOST=...
SMTP_PORT=587
SMTP_USER=...
SMTP_PASSWORD=...
SMTP_SENDER=praxis@localhost
SMTP_USE_TLS=true

# Cifrado de campos sensibles
FIELD_ENCRYPTION_KEYS=...   # versionadas
```

`AuthSettings.from_env` valida la configuración de autenticación cuando se construye y falla rápido si `PRAXIS_AUTH_REQUIRED=true` y falta el secreto JWT o es inválido.

## Base de datos

- **Extensiones:** `vector` (pgvector), `postgis`, `pgcrypto` (si aplica).
- **Migraciones:** Alembic (`migrations/`). La migración inicial crea el esquema tenant, las políticas RLS y el rol `praxis_app`; se aplica con `uv run alembic upgrade head` y `DATABASE_URL`.
- **RLS:** `app/db/rls.py` inyecta `praxis.company_id` por transacción. El código de aplicación debe usar `company_session(engine, company_id)` para cualquier consulta tenant.
- La migración `0002_tool_execution_log` añade la tabla de auditoría de ejecuciones con la misma política RLS; la `0003_integration_persistence` añade eventos, contratos, reglas de aviso y disparos con la misma política.
- `create_app` usa stores SQLAlchemy cuando hay `DATABASE_URL`; sin ella mantiene los stores en memoria para desarrollo y tests. Los adaptadores reales se instalan desde `app/providers/adapters.py` según los flags anteriores.
- **Seeders:** CLI independiente (no dentro de FastAPI), ejecutable por cron.
  - `uv run python scripts/seed_demo.py` crea/actualiza los tres tenants demo y las fuentes globales con UUID fijos.
  - Idempotentes, versionados y auditables (`created_by: seeder`, `source`).
  - Datasets pendientes: festivos, tipos de IVA, plazos fiscales, municipios (8.131) y CNAE.
- **Backups:** `pg_dump` diario + retención; probar restauración mensualmente.

## Observabilidad (estado actual / objetivo)

| Aspecto | Estado actual | Objetivo |
|---|---|---|
| Logs | Logging estándar en puntos concretos | `structlog` JSON a stdout |
| Correlación | `request_id` en contexto/headers cuando aplica | `asgi-correlation-id` end-to-end |
| Errores | No integrado | `sentry-sdk` opcional |
| Métricas | No integrado | `prometheus-client` |
| Tracing | No integrado | OpenTelemetry (v2) |

Métricas mínimas:

- Latencia p50/p95 por tool.
- Tasa de error y de fallback por proveedor.
- Ratio de cache hit.
- Llamadas por tenant/herramienta (cuotas).
- Tools con `partial_result` o `warnings`.

## CI/CD

Pipeline mínimo:

1. `uv sync --frozen` y `uv export --frozen --no-hashes --no-emit-project` + `uvx pip-audit -r ...` (auditoría de dependencias).
2. `uv run ruff check .` + `uv run ruff format --check .`.
3. `uv run pyright` (type checking estricto).
4. `uv run python scripts/check_markdown.py` (enlaces, anclas y frontmatter).
5. `uv run pytest -q --cov=app --cov-report=xml --cov-fail-under=80` y cobertura ≥ 90 % en lógica determinista.
6. Tests de integración con `testcontainers[postgres]` (RLS): `uv run pytest -m integration`.
7. Pendiente de automatizar: build/push de imagen en CI, despliegue a staging y smoke post-deploy. El build local se verifica con `docker compose build`.

Despliegue:

- Imágenes versionadas; sin cambios destructivos sin migración previa.
- `/health`: liveness (estado/versión/nº de tools). `/readyz`: readiness con check de DB cuando `DATABASE_URL` está configurada (503 si falla); Redis pendiente hasta que la app lo consuma.
- `docker-compose.yml` incluye servicio `migrate` one-shot (`alembic upgrade head`) antes de `api`.
- Rolling restart con el proxy manteniendo conexiones.

## Rendimiento y límites

- `httpx` disponible para clientes externos; timeouts, reintentos (`stamina`) y límites por proveedor: *(objetivo, pendiente de estandarizar)*.
- `orjson` como `default_response_class`: *(objetivo)*, no configurado en `create_app`.
- `polars` para CSV/Excel: *(objetivo)*, no es dependencia actual.
- Rate limiting (`slowapi`/`fastapi-limiter`) por usuario/empresa/tool: *(objetivo)*, no implementado.
- Presupuesto de llamadas externas por ventana para evitar bucles de agentes: *(objetivo)*.

## Escalado (futuro)

- La API es casi stateless: escalado horizontal detrás del proxy.
- Redis compartido para caché/colas; PostgreSQL con réplicas de lectura si hace falta.
- Documentos a S3/MinIO en v2; URLs firmadas.
- Multi-instancia por tenant aislada por `company_id` y RLS.

## Riesgos operativos

| Riesgo | Mitigación |
|---|---|
| Caída de API externa | Fallback + circuit breaker + caché por vigencia |
| Fuga entre tenants | RLS + tests de aislamiento en CI |
| Crecimiento de documentos | Límites de tamaño + S3 en v2 |
| Secretos filtrados | `.env` fuera de git + rotación |
| Migraciones fallidas | Backups + migraciones reversibles |
