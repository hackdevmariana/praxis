# Changelog

Todas las entradas notables se documentarán en este archivo. Formato: Keep a Changelog. Versión: SemVer.

## [Unreleased]

### Added

- 21 tools del MVP expuestas por REST y MCP.
- `/health`, autenticación JWT/API key, toolsets por tenant, idempotencia y auditoría.
- Stores SQLAlchemy con RLS, migraciones Alembic y seeder demo.
- Documentación base, 47 specs de tools, índices, CI y comprobador de Markdown.
- 4 tools v2 de finanzas determinista: `finance.business_kpi`, `finance.ebitda`, `finance.break_even` y `finance.cashflow_13w`.
- Adaptadores reales configurables para Google Calendar OAuth, OCR Tesseract, WeasyPrint, almacenamiento local, persistencia SQL de eventos/contratos/avisos y notificación SMTP.
- 4 tools v2 de compras: `procurement.detect_price_increase`, `procurement.savings_ledger`, `procurement.renewal_calendar` y `procurement.rfp_generation`.
- Migración `0004_procurement_v2` con `savings_entries` y RLS; repositorios SQL de ahorros y renovaciones y `ArtifactStore.save_artifact`.
- 3 tools v2 de energía determinista: `energy.carbon_footprint`, `energy.tariff_simulator` y `energy.self_consumption_payback`.
- 3 tools v2 de energía con datos externos: `energy.pvpc_hourly`, `energy.cheapest_hours` y `energy.omie`; spec `energy.omie` y capturas reales ESIOS/OMIE en tests.
- 5 tools v2 de legal y simulación: `legal.severance_calc`, `legal.collective_agreement` (con snapshot local REGCON), `legal.company_risk` (con snapshot local BORME/Concursal), `sim.hiring_simulator` y `sim.solar_payback`.
- 4 tools v2 de finanzas/tesorería: `finance.budget_variance`, `finance.kpi_status`, `finance.invoice_aging` y `finance.factoring_simulation`.
- Gateway determinista en `channels/` con `intents.yaml`, router regex → fuzzy, extracción de entidades, endpoint `POST /api/gateway/v1/messages` y 9 intenciones de solo lectura.
- Cobertura de evals del gateway para `design.palette` y `design.system` (24 frases) y auditoría `pip-audit` en CI.
- 2 tools v2 con conectores sandbox: `finance.bank_transactions` (GoCardless) y `finance.accounting_snapshot` (Holded).
- Adaptadores fail-closed de GoCardless y Holded configurables por entorno, con caché TTL, paginación, mapeo de errores y specs dedicadas.
- Semantic-router local opcional en el gateway (`fastembed` + `intfloat/multilingual-e5-small`) y catálogo de delegación al arnés sin llamada LLM server-side.
- Motor `app/sim/` de pipelines declarativas con traza por paso, consolidación de avisos y errores con `pipeline`/`step`.
- 2 simuladores compuestos `praxis-sim`: `sim.solar_investment` y `sim.hiring_decision`, con specs, golden cases y catálogo actualizado.
- Adaptador documental S3/MinIO (`PRAXIS_DOCUMENTS_ADAPTER=s3`) con blobs/secuencias/índice en bucket, ETag/`IfMatch`, URLs firmadas y SSE opcional.
- Verificación OIDC bearer/JWKS (solo verificación, sin login): `TokenVerifier` con `LocalJwtVerifier` HS256 y `OidcVerifier` RS256/384/512/ES256, validación `iss/aud/exp` y claims `company_id/role/scopes`.
- Design tokens (ADR-012/013): `design_templates` global + `PRAXIS_DESIGN_REPOSITORY=sql`; tools `design.palette/typography/layout/system` (JSON puro, seed/brand_key, contraste WCAG, taxonomía normalizada); ingesta offline `scripts/ingest_design_templates.py`.
- `grants.search_bdns` (v0.1.0): búsqueda de convocatorias BDNS/SNPSAP (API pública JSON, sin auth) con filtros, paginación, dedupe por `grant_id`, mapeo defensivo, caché 12h y warnings `no_deadline`/`partial_results`/`items_missing_fields`. Spec promovida a `v2`.
- `audit.web_basic` (v0.1.0): auditoría web básica con cliente HTTP endurecido anti-SSRF (validación DNS por salto, sin redirects a redes privadas/metadata, máx. 5 redirects), sonda TLS, scoring determinista 0-100 y caché 24h. Spec promovida a `v2`.
- Gateway: intenciones read-only `grants.search` y `audit.web` (9 intenciones totales); `routing_phrases.json` 24→28.
- Tool v2 `qr.generate`: QR PNG/SVG determinista con `segno`/`Pillow`, dedupe por hash en `ArtifactStore.find` y fallo `provider_unavailable` para `track_scans` (servicio de enlaces en v3).
- Endpoint `/readyz` (readiness con check de BD, 503 en fallo) y stack Docker versionado: `Dockerfile` multi-stage (uv + WeasyPrint + tesseract), `docker-compose.yml` (`migrate`/`api`/`db` + `redis`/`reverse` preview) y `.dockerignore`.
- Guía operativa de provisión por entorno de secretos y binarios (`docs/18-secrets-and-binaries.md`): OAuth/Google, Tesseract, WeasyPrint, SMTP, checklist y otros secretos.

### Changed

- Catálogo cerrado a 55/55: 21 MVP, 34 v2 implementadas, 0 backlog; docs/README/CHANGELOG alineados.
- Configuración de Ruff, Pyright y cobertura ampliada a `channels/`.
- Roadmap v2: los webhooks y la mensajería (WhatsApp/Telegram) quedan fuera de alcance; la comunicación con el usuario la hace el agente/cliente.
- Acciones de CI actualizadas a `actions/checkout@v5` y `astral-sh/setup-uv@v7` (Node 24).

### Deprecated

### Removed

### Fixed

- Patrones de `design.*` en `intents.yaml` normalizados sin tildes, para que matcheen por regex tras `unidecode`.

### Security
