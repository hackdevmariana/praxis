---
estado: MVP
version: 0.1.0
---

# Conectores e integraciones

`praxis-biz` conecta la instalación con servicios externos del tenant mediante **conectores**. Están implementados **Google Calendar** (OAuth por usuario) y los conectores sandbox de **GoCardless** y **Holded**. El resto se documenta como backlog.

## Modelo

| Entidad | Función |
|---|---|
| `Integration` | Conexión de una empresa/usuario a un proveedor. Estado, scopes, cursor de sync. |
| `IntegrationCredential` | Credenciales cifradas (access/refresh token, api key) con rotación. |
| `SyncLog` | Historial de sincronizaciones (operación, cursor, contadores, errores). |

Ver [`05-data-models.md`](05-data-models.md).

## OAuth: Google Calendar (MVP)

- **Por usuario:** cada persona conecta su cuenta. Permite separar agenda personal y de empresa.
- Scopes mínimos: lectura y escritura de eventos (`calendar.events`).
- Flujo OAuth 2.0 implementado con refresh token provisionado por instalación; la consola de consentimiento y el almacenamiento cifrado de tokens por usuario son responsabilidad del despliegue.
- El `calendar_id` distingue calendario (personal, empresa, recurso).
- Escritura (`calendar.create_event`) requiere `requires_confirmation: true`, `idempotency_key` y guarda un espejo en `calendar_events` cuando se activa `PRAXIS_EVENT_REPOSITORY=sql`.
- Las tools consumen un `CalendarConnector` inyectable. Sin conector configurado fallan con `connector_not_connected`; token caducado → `connector_auth_expired`.
- Activación: `PRAXIS_CALENDAR_ADAPTER=google` con `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` y `GOOGLE_REFRESH_TOKEN`, o `PRAXIS_GOOGLE_ACCESS_TOKEN` para cuentas de servicio.

### Sincronización

- **Incremental** con `syncToken` de Google; `sync_cursor` en `Integration`.
- Webhooks (push channels) como v2; en MVP, sincronización bajo demanda al listar eventos.
- `SyncLog` registra `full_sync` / `incremental` con contadores y errores.
- Si el token caduca o se revoca → `status: expired|revoked` y aviso al usuario.

### Datos y privacidad

- Los eventos son `personal`: RLS por `company_id` y cifrado de campos sensibles.
- No se sincronizan más campos de los necesarios para las tools.
- El usuario puede revocar el conector y borrar sus credenciales.

## Banca sandbox: GoCardless (v2)

- Conector de solo lectura sobre GoCardless Bank Account Data: `GET /api/v2/accounts/{id}/transactions/`.
- Autenticación Bearer con access token provisionado por instalación; el flujo OAuth `POST /api/v2/token/new/` y la renovación automática siguen pendientes.
- Se consumen solo movimientos `booked`; los `pending` se ignoran.
- Activación: `PRAXIS_BANK_ADAPTER=gocardless` y `PRAXIS_GOCARDLESS_ACCESS_TOKEN`; opcionalmente `PRAXIS_GOCARDLESS_BASE_URL`, `PRAXIS_GOCARDLESS_CURRENCY` y `PRAXIS_GOCARDLESS_TIMEOUT`.
- Sin token → `connector_not_connected`; 401 → `connector_auth_expired`; 403 → `permission_denied`; 429 → `rate_limited`; resto → `provider_unavailable`.
- La tool `finance.bank_transactions` cachea 5 minutos por tenant, cuenta y rango. Los datos son `sensitive`.

## Contabilidad sandbox: Holded (v2)

- Conector de solo lectura sobre Holded API v2: `/api/v2/accounting-accounts` y `/api/v2/ledger-entries`.
- Autenticación Bearer con API key provisionada por instalación; no se exponen credenciales en logs ni metadatos.
- Paginación de apuntes por `cursor` con `limit=200` y máximo `PRAXIS_HOLDED_MAX_PAGES` páginas (10 por defecto).
- Activación: `PRAXIS_ACCOUNTING_ADAPTER=holded` y `PRAXIS_HOLDED_API_KEY`; opcionalmente `PRAXIS_HOLDED_BASE_URL`, `PRAXIS_HOLDED_CURRENCY` y `PRAXIS_HOLDED_TIMEOUT`.
- Sin API key → `connector_not_connected`; 401 → `connector_auth_expired`; 403 → `permission_denied`; 429 → `rate_limited`; resto → `provider_unavailable`.
- La tool `finance.accounting_snapshot` cachea 5 minutos y marca los datos como `business`.

## Conectores de backlog

| Conector | Tipo | Uso | Estado |
|---|---|---|---|
| Microsoft 365 / Outlook | OAuth | Agenda y correo | v2 |
| Contasimple | API key | Facturación y contabilidad | v2 |
| WhatsApp Business API | API key/webhook | Notificaciones y canal | v2 |
| Stripe / Redsys | API key | Pagos y enlaces QR | backlog |
| Google Search Console | OAuth | SEO y palabras clave | backlog |
| Meta / LinkedIn | OAuth | Publicación de contenidos | backlog |

## Patrón de conector

Todo conector implementa:

1. **Autenticación:** OAuth o API key; credenciales cifradas.
2. **Descubrimiento:** capacidades y scopes disponibles.
3. **Sincronización:** full e incremental con cursores.
4. **Errores:** backoff y circuit breaker objetivo; reintentos con `stamina` pendientes de estandarizar.
5. **Revocación:** limpieza de credenciales y datos asociados.
6. **Auditoría:** `SyncLog` y `AuditLog`.

## Reglas

- Un conector nunca expone datos de otro tenant.
- Las credenciales nunca se registran en logs.
- La sincronización es idempotente y reanudable por cursor.
- Si un conector falla, las tools dependientes devuelven `provider_unavailable` con `metadata.errors`; nunca datos inventados.
- Los scopes se solicitan al mínimo necesario y se documentan al usuario.

## Fuera del MVP

- Sincronización por webhooks.
- OAuth completo de PSD2 y conciliación bancaria.
- Múltiples cuentas por proveedor (solo una por usuario en MVP).
