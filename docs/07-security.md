---
estado: MVP
version: 0.1.0
---

# Seguridad y multi-tenancy

## Modelo de amenaza resumido

- **Aislamiento entre empresas:** el fallo más grave sería filtrar datos de un tenant a otro.
- **Herramientas con efectos:** crear eventos, generar facturas o programar alertas pueden causar daño si se invocan sin control.
- **Credenciales externas:** tokens OAuth y claves de API son objetivo de robo.
- **Datos personales:** nóminas, NIF, IBAN y agendas requieren protección reforzada (GDPR).

## Autenticación (MVP + v2 OIDC) — implementado

El servidor acepta credenciales locales (MVP) y, opcionalmente, verificación OIDC (v2). PRAXIS no implementa login OIDC; solo verifica bearer tokens emitidos por un IdP.

| Credencial | Cabecera | Uso |
|---|---|---|
| JWT | `Authorization: Bearer <jwt>` | Sesión de usuario/empresa |
| API key | `X-API-Key: <key_id>.<secret>` | Cliente máquina a máquina |

- **API key:** formato `<key_id>.<secret>`; se almacena únicamente el hash **Argon2id** (`argon2-cffi`) de la clave completa, nunca en claro. El prefijo `key_id` permite localizar un único registro sin verificar todos los hashes. El registro incluye `user_id`, `company_id`, `role`, `scopes`, `expires_at` e `is_active`.
- **JWT local:** firmado por la instalación con **HS256** (`PyJWT`, sin `python-jose`), claims obligatorios `sub`, `company_id`, `role`, `scopes`, `iat`, `exp`, `iss` y `aud`. Vida máxima por defecto: 30 minutos; el secreto debe tener al menos 32 caracteres.
- **OIDC (v2, solo verificación):** si `PRAXIS_OIDC_ISSUER` y `PRAXIS_OIDC_AUDIENCE` están configurados, PRAXIS valida bearer JWT RS256/384/512/ES256 contra JWKS del IdP (discovery o `PRAXIS_OIDC_JWKS_URI`). Verifica `iss`, `aud`, `exp` y exige claims `company_id`, `role`, `scopes`; si faltan, fail-closed.
- **Identidad:** `ToolContext` se construye exclusivamente desde el token o la API key. Nunca se acepta `company_id` del cuerpo de la petición.
- **Confirmación:** las tools con efectos leen `X-PRAXIS-Confirm: true`. El ejecutor también rechaza la llamada si falta, antes de invocar el handler.
- **Modo desarrollo:** `PRAXIS_AUTH_REQUIRED=false` (por defecto en local) crea un contexto con scope comodín `*`. En producción debe valer `true`; un scope `*` real se rechaza.
- **MCP OAuth:** `authlib` se reserva al flujo OAuth de Google Calendar (por usuario), no a la identidad de PRAXIS.
- **2FA/TOTP** (`pyotp`): backlog cercano; barato y demandado por gestorías.

Variables: `PRAXIS_AUTH_REQUIRED`, `PRAXIS_JWT_SECRET` (o `PRAXIS_SECRET_KEY`), `PRAXIS_JWT_ALGORITHM=HS256`, `PRAXIS_JWT_ISSUER`, `PRAXIS_JWT_AUDIENCE`, `PRAXIS_JWT_EXPIRES_MINUTES`, `PRAXIS_API_KEYS_FILE`, `PRAXIS_OIDC_ISSUER`, `PRAXIS_OIDC_AUDIENCE`, `PRAXIS_OIDC_JWKS_URI`.

Operación:

```bash
# Genera el hash Argon2id de "key-1.<secret>" para PRAXIS_API_KEYS_FILE
uv run python scripts/hash_api_key.py

# Emite un JWT de desarrollo con el secreto y los claims indicados
PRAXIS_JWT_SECRET=... uv run python scripts/issue_token.py \
  --subject user-1 --company-id 11111111-1111-4111-8111-111111111111 \
  --role admin --scope finance.calculate --minutes 30
```

Formato de `PRAXIS_API_KEYS_FILE` (solo hashes, nunca la clave en claro):

```json
{
  "keys": [
    {
      "key_id": "key-1",
      "key_hash": "$argon2id$v=19$m=65536,t=3,p=4$...",
      "user_id": "user-1",
      "company_id": "11111111-1111-4111-8111-111111111111",
      "role": "manager",
      "scopes": ["finance.calculate", "documents.read"],
      "expires_at": "2027-01-01T00:00:00+00:00",
      "is_active": true
    }
  ]
}
```

### Scopes y permisos

- Scopes por dominio y acción: `finance.calculate`, `calendar.read`, `calendar.write`, `documents.write`, `design.read`, etc.
- `Permission` asocia `tool_name` + `role` a `can_read`, `can_write` y `requires_confirmation`.
- Toda tool declara `permissions`; el ejecutor comprueba que el contexto cubre **todos** los scopes y devuelve `permission_denied` si falta alguno.
- El rechazo por credenciales ausentes o inválidas es HTTP `401` (`authentication_required` / `invalid_token`); el rechazo por scope o confirmación usa el sobre de error de la tool.
- La intersección con `TenantProfile` y `ToolActivation` se resuelve mediante `ToolAccessPolicy` (`app/tenancy.py`): `SqlAlchemyToolAccessPolicy` lee ambas tablas bajo RLS cuando hay `DATABASE_URL`, y existen políticas inyectables en memoria para desarrollo/tests. Pendiente: overrides de catálogo/permisos por rol más ricos en base de datos.

## Multi-tenancy

### Aislamiento por RLS

- Todas las tablas tenant-scoped llevan `company_id NOT NULL` y RLS activado.
- Cada conexión fija `praxis.company_id` desde el `ToolContext` antes de ejecutar (vía `app/db/rls.py:set_company_context` / `company_session`).
- Sin contexto, las tablas tenant devuelven cero filas (deny by default).
- Las tablas globales no tienen política y son de solo lectura para tenants.

```sql
ALTER TABLE document ENABLE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation ON document
  USING (company_id = NULLIF(current_setting('praxis.company_id', true), '')::uuid);
```

- Se prueba con `testcontainers[postgres]`: un tenant nunca ve filas de otro.

### Aislamiento en caché

- **Caché compartida** (clima, divisas, geocoding): clave sin `company_id`.
- **Caché operacional** (KPIs, documentos, previsor): clave **incluye** `company_id`.
- Un error de clave de caché es una fuga de datos: se revisa en tests.

### Almacenamiento de documentos

- MVP local en VPS (`PRAXIS_DOCUMENTS_ADAPTER=local`), con nombres opacos (UUID) y ruta fuera del webroot.
- v2 S3/MinIO (`PRAXIS_DOCUMENTS_ADAPTER=s3`): blobs, secuencias e índice en bucket; ETag/`IfMatch` para escrituras condicionales; URLs firmadas con TTL configurable; SSE opcional (`PRAXIS_S3_SERVER_SIDE_ENCRYPTION`).
- Validación de cabecera y tamaño en el adaptador (objetivo: `python-magic`, no incluido en el MVP).
- Límite de tamaño y antivirus/escaneo pendientes.

## Protección de datos

### Cifrado

- **En tránsito:** TLS obligatorio en producción.
- **En reposo (campos sensibles):** envelope encryption con `cryptography` para `nif`, `salary_gross`, `gross`, `net`, IBAN, tokens OAuth.
- **Rotación de claves:** no se usa `sqlalchemy-utils.EncryptedType`; se implementa sobre cifrado con clave por versión.
- **Secretos de aplicación:** `.env` fuera del repositorio; nunca en git.

### Clasificación

| Clase | Ejemplos | Tratamiento |
|---|---|---|
| `public` | Clima, divisas, unidades, fechas | Sin restricción |
| `business` | Facturas, márgenes, KPIs | RLS + cifrado en exportaciones |
| `personal` | Agenda, NIF, email, teléfono | RLS + cifrado de campos + minimización |
| `sensitive` | Nóminas, salarios, datos de salud | Cifrado de campo + acceso restringido |

### GDPR

- **Base legal y consentimiento:** `DataConsent` por finalidad (`analytics`, `marketing`, `service`).
- **Derecho de acceso y portabilidad:** exportación por `company_id`/`user_id`.
- **Derecho al olvido:** al borrar una empresa se eliminan sus filas tenant (todas con `company_id`); `AuditLog` se anonimiza, no se borra.
- **Minimización:** solo se guardan los datos necesarios para la herramienta.
- **Retención:** política explícita por tabla (ver abajo).
- **Auditoría de acceso a datos personales:** no basta el log de ejecuciones; se registra quién accedió a qué dato personal.

### Retención (propuesta a validar)

| Dato | Retención | Acción |
|---|---|---|
| `ToolExecutionLog` | 12 meses | Borrado o agregación |
| `AuditLog` | 24 meses | Append-only, anonimización |
| `Message` (contenido) | 6 meses | Borrado del contenido, metadatos |
| Documentos | Mientras el tenant exista | Borrado con la empresa |
| Caché operacional | TTL corto | Expiración automática |
| `ConversationContext` | 5 min (Redis; diseño objetivo) | Expiración |

Estos plazos se documentan como configurables y se validan legalmente (ver [`12-legal-notes.md`](12-legal-notes.md)).

## Herramientas con efectos

- `is_read_only: false` obliga a declarar idempotencia y `idempotency_key`.
- `requires_confirmation: true` en `calendar.create_event`, `documents.generate_invoice` y `alerts.contract_renewal`.
- El ejecutor deduplica centralmente por `scoped_key(tool, company_id, idempotency_key)` con `input_hash` de los parámetros (sin la propia clave) y TTL de 30 días. Reutilizar una clave con parámetros distintos devuelve `conflict`. El almacén es `SqlAlchemyIdempotencyStore` (`idempotency_records`, bajo RLS) cuando hay `DATABASE_URL`; sin BD se usa `InMemoryIdempotencyStore` (desarrollo/tests).
- Las escrituras se validan contra permisos y tenant antes de ejecutar.

## Herramientas de auditoría web (anti-SSRF)

`audit.web_basic` realiza peticiones HTTP salientes controladas por parámetros de usuario. Mitigaciones obligatorias:

- Solo `http/https`, puertos 80/443, sin credenciales en URL.
- Resolución DNS previa a cada petición (incluidos redirects) y rechazo si **cualquier** IP resuelta es privada, loopback, link-local, multicast, reservada, unspecified o de metadatos cloud (`169.254.169.254`, `100.100.100.200`) → `invalid_params` con `details.reason=ssrf_blocked`.
- Redirects manuales, máximo 5 saltos, cada destino revalidado.
- Timeout acotado, sin cookies/credenciales, cuerpo no consumido.
- **Riesgo residual (TOCTOU/DNS rebinding):** existe ventana entre validación DNS y conexión TCP. Mitigación futura: pinning de IP post-resolución o conector de red con política egress. Documentado en la spec `docs/tools/audit/web_basic.md`.

## Gateway y delegación

- El router semántico es local y opcional: usa `fastembed` con `intfloat/multilingual-e5-small` y no envía mensajes a un proveedor de embeddings remoto.
- Los mensajes y las credenciales del contexto nunca se incluyen en el bloque `fallback`; solo se devuelven nombre, descripción y JSON Schema de tools de lectura.
- El catálogo fallback filtra `read_only: true` y `requires_confirmation: false`; las tools con efectos siguen sujetas a permisos, confirmación, idempotencia y RLS en `praxis-core`.
- Con `PRAXIS_GATEWAY_LLM_FALLBACK=delegated` el gateway marca `reason: "llm_fallback_required"` y no ejecuta ninguna tool. La selección la hace el LLM del arnés del cliente, que paga sus propios tokens.
- Si el modelo semántico no está instalado o falla, el router vuelve a regex/fuzzy y la petición sigue siendo determinista.

## Rate limiting

- *(Objetivo)* `slowapi`/`fastapi-limiter` por usuario, empresa y herramienta; no implementado en el MVP.
- *(Objetivo)* Límites alineados con `ToolActivation.limits_override` y con los proveedores externos.
- *(Objetivo)* Protección contra bucles de un agente: presupuesto de llamadas por ventana.

## Auditoría

`ToolExecutionLog` y `AuditLog` registran:

- Implementado: `execution_time_ms`, `success`, código de error, `input_hash`, idempotencia y fuente por ejecución. No se guardan parámetros ni salidas en claro en el store inyectable del MVP.
- `request_id`, usuario, empresa, canal y tool/versión cuando están disponibles en el contexto.
- `success`/`error` y `warnings`; `execution_method`, `cache_hit`, `provider_calls` y `legal_disclaimer_shown` son diseño objetivo.
- Para datos personales, acción y recurso accedido: diseño objetivo.

`request_id` se propaga en el contexto/headers cuando aplica. La correlación end-to-end con `asgi-correlation-id` y logs `structlog` es objetivo de observabilidad.

## Checklist de seguridad del MVP

- [x] RLS activo en todas las tablas tenant + tests de aislamiento.
- [x] API keys hasheadas con Argon2id y nunca logueadas.
- [x] JWT con expiración y validación de scopes.
- [ ] Cifrado de campos sensibles + gestión de claves.
- [ ] Validación de tipo real de archivos subidos.
- [x] `requires_confirmation` en tools con efectos (cabecera de confirmación; UI real pendiente).
- [ ] Rate limiting por tenant/tool.
- [ ] Retención y borrado GDPR documentados e implementados.
- [ ] Secretos fuera del repositorio.
- [x] Dependencias auditadas (`pip-audit` en CI).
