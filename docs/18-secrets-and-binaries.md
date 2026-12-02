---
estado: MVP
version: 0.1.0
---

# Secretos y binarios por entorno

Guía operativa para provisionar credenciales, claves y binarios de sistema que PRAXIS no versiona. El inventario canónico de variables está en [`.env.example`](../.env.example); la configuración de infraestructura en [`10-infrastructure.md`](10-infrastructure.md) y el modelo de seguridad en [`07-security.md`](07-security.md).

## Principios

- **Nunca en git:** `.env`, ficheros de claves, tokens y dumps quedan fuera del repositorio (`.gitignore` ya excluye `.env`).
- **Por instalación:** cada despliegue self-hosted tiene sus propios secretos; no se comparten entre tenants ni entre entornos.
- **Mínimo privilegio:** cada credencial solo con los scopes/permisos que requiere la tool.
- **Fail-closed:** si falta una credencial o binario, el adaptador no se activa y la tool devuelve `provider_unavailable`/error controlado; no se simulan integraciones reales.
- **Rotación:** cualquier secreto expuesto se rota inmediatamente; registrar la rotación en el registro operativo (sin el valor).

## Checklist general por entorno

| Paso | Verificación |
|---|---|
| 1. Variables | Copiar `.env.example` como base, rellenar solo las necesarias, permisos `0600`. |
| 2. Secretos | Generar JWT/API keys con alta entropía; no reutilizar entre `local/staging/production`. |
| 3. Binarios | Instalar libs de sistema requeridas por los adaptadores activos; verificar con smoke test. |
| 4. Auth | `PRAXIS_AUTH_REQUIRED=true` fuera de local; `PRAXIS_JWT_SECRET` ≥ 32 caracteres. |
| 5. BD | `DATABASE_URL` apunta al rol `praxis_app` (no superusuario) en la app; migraciones con rol privilegiado. |
| 6. Smoke | `GET /health` y `GET /readyz`; ejecutar una tool por adaptador activo. |

## 1. OAuth / Google Calendar

Usado por `calendar.list_events` y `calendar.create_event` cuando `PRAXIS_CALENDAR_ADAPTER=google`.

### Variables

| Variable | Obligatoria | Notas |
|---|---|---|
| `PRAXIS_CALENDAR_ADAPTER` | Sí | `google` para activar el adaptador real. |
| `GOOGLE_CLIENT_ID` | Sí (refresh flow) | Cliente OAuth 2.0 en Google Cloud Console. |
| `GOOGLE_CLIENT_SECRET` | Sí (refresh flow) | Secreto del cliente OAuth. |
| `GOOGLE_REFRESH_TOKEN` | Sí (refresh flow) | Token offline por instalación/usuario autorizado. |
| `GOOGLE_TOKEN_URL` | No | Por defecto `https://oauth2.googleapis.com/token`. |
| `PRAXIS_GOOGLE_ACCESS_TOKEN` | Alternativa | Token estático para cuentas de servicio/pruebas; evita refresh flow. |

### Provisión

1. Crear proyecto en Google Cloud Console, habilitar **Google Calendar API**.
2. Configurar pantalla de consentimiento OAuth (interno/externo según caso) y scopes mínimos: `https://www.googleapis.com/auth/calendar.events` o el subconjunto necesario.
3. Crear credencial OAuth tipo "Desktop app" o "Web application" según flujo operativo; obtener `client_id` y `client_secret`.
4. Obtener `refresh_token` con consentimiento offline del usuario titular del calendario. El token se almacena como secreto de instalación, nunca en BD de aplicación en claro.
5. Inyectar variables en el entorno/secret manager; reiniciar la app.

### Verificación

```bash
# Con la app levantada y adaptador configurado:
curl -s -X POST http://localhost:8000/api/tools/calendar.list_events \
  -H 'Content-Type: application/json' \
  -d '{"calendar_id":"primary","time_min":"2026-01-01T00:00:00Z","time_max":"2026-01-02T00:00:00Z"}'
```

Si faltan credenciales, el adaptador falla cerrado (`provider_unavailable`/`ToolError` controlado).

### Rotación

- Revocar el refresh token en Google Account / Cloud Console.
- Emitir nuevo consentimiento offline y actualizar `GOOGLE_REFRESH_TOKEN`.
- Rotar `GOOGLE_CLIENT_SECRET` si hubo exposición; actualizar Console y entorno.

## 2. Tesseract (OCR)

Usado por `documents.extract_invoice` cuando `PRAXIS_OCR_ADAPTER=tesseract`.

### Variables

| Variable | Obligatoria | Notas |
|---|---|---|
| `PRAXIS_OCR_ADAPTER` | Sí | `tesseract` para activar OCR. |
| `PRAXIS_TESSERACT_LANGUAGES` | No | Por defecto `spa+eng`. |

### Binarios de sistema

| Entorno | Instalación |
|---|---|
| Debian/Ubuntu | `apt-get install tesseract-ocr tesseract-ocr-spa tesseract-ocr-eng` |
| Alpine | `apk add tesseract-ocr tesseract-ocr-data-spa tesseract-ocr-data-eng` |
| macOS (brew) | `brew install tesseract tesseract-lang` |
| Docker (imagen PRAXIS) | Incluido en el `Dockerfile` versionado. |

### Verificación

```bash
tesseract --version
tesseract --list-langs | grep -E 'spa|eng'
```

Smoke funcional: invocar `documents.extract_invoice` con un PDF escaneado; sin binario/lengua, la tool falla cerrado con error controlado.

## 3. WeasyPrint (PDF)

Usado por `documents.generate_invoice` cuando `PRAXIS_PDF_RENDERER=weasyprint`.

### Variables

| Variable | Obligatoria | Notas |
|---|---|---|
| `PRAXIS_PDF_RENDERER` | Sí | `weasyprint` para renderizado real. |
| `PRAXIS_DOCUMENTS_ADAPTER` | Recomendado | `local` o `s3`; define dónde se guarda el PDF. |
| `PRAXIS_DOCUMENTS_DIR` | Para `local` | Directorio fuera del webroot, escribible por el usuario del proceso. |

### Binarios/librerías de sistema

WeasyPrint requiere Pango/Cairo/GDK-PixBuf y fuentes. Sin estas libs el paquete Python puede instalarse pero fallar al renderizar.

| Entorno | Instalación |
|---|---|
| Debian/Ubuntu | `apt-get install libcairo2 libpango-1.0-0 libpangocairo-1.0-0 libpangoft2-1.0-0 libgdk-pixbuf-2.0-0 libharfbuzz0b libfontconfig1 shared-mime-info fonts-liberation` |
| Alpine | `apk add cairo pango gdk-pixbuf harfbuzz fontconfig ttf-liberation` (paquetes equivalentes; verificar nombres por versión). |
| macOS (brew) | `brew install pango gdk-pixbuf libffi` |
| Docker (imagen PRAXIS) | Incluido en el `Dockerfile` versionado. |

### Verificación

```bash
python -c "from weasyprint import HTML; HTML(string='<h1>ok</h1>').write_pdf('/tmp/weasy-smoke.pdf'); print('ok')"
```

Si faltan libs, WeasyPrint lanza `OSError`/import/render error; el adaptador debe exponer fallo controlado (no stack trace al cliente).

## 4. SMTP (avisos)

Usado por `alerts.contract_renewal` cuando `PRAXIS_ALERT_NOTIFIER=smtp`.

### Variables

| Variable | Obligatoria | Notas |
|---|---|---|
| `PRAXIS_ALERT_NOTIFIER` | Sí | `smtp` para activar envío real. |
| `SMTP_HOST` | Sí | Host del relay SMTP. |
| `SMTP_PORT` | No | Por defecto `587`. |
| `SMTP_USER` | Según relay | Usuario SMTP; vacío si el relay es interno autenticado por IP. |
| `SMTP_PASSWORD` | Según relay | Secreto; tratar como contraseña. |
| `SMTP_SENDER` | No | Por defecto `praxis@localhost`; usar un remitente válido del dominio. |
| `SMTP_USE_TLS` | No | Por defecto `true` (STARTTLS). |

### Provisión

1. Usar un relay transaccional (SES, Postfix interno, Mailgun SMTP, etc.) con remitente autorizado (SPF/DKIM/DMARC fuera del alcance de PRAXIS, pero necesarios para entregabilidad).
2. Crear credencial SMTP con alcance mínimo (solo envío desde el remitente configurado).
3. Inyectar secretos en entorno/secret manager; no ponerlos en ficheros versionados ni en logs.
4. En redes corporativas, permitir salida al puerto SMTP configurado.

### Verificación

Smoke controlado en staging: activar `PRAXIS_ALERT_NOTIFIER=smtp` con un buzón de prueba y ejecutar un caso que dispare `alerts.contract_renewal` con confirmación; confirmar recepción y ausencia de secretos en logs.

### Rotación

- Rotar `SMTP_PASSWORD` en el proveedor y actualizar el entorno.
- Si se usa token/app password, revocar el anterior antes o inmediatamente después del despliegue.

## Otros secretos y binarios

Los siguientes componentes también requieren provisión por entorno; su detalle operativo está en los docs enlazados:

| Componente | Variables / binarios | Referencia |
|---|---|---|
| Autenticación PRAXIS | `PRAXIS_AUTH_REQUIRED`, `PRAXIS_JWT_SECRET`, `PRAXIS_API_KEYS_FILE` | [`07-security.md`](07-security.md) |
| OIDC (v2, solo verificación) | `PRAXIS_OIDC_ISSUER`, `PRAXIS_OIDC_AUDIENCE`, `PRAXIS_OIDC_JWKS_URI` | [`07-security.md`](07-security.md) |
| Base de datos | `DATABASE_URL`, `PRAXIS_DB_APP_PASSWORD`, rol `praxis_app` | [`10-infrastructure.md`](10-infrastructure.md), [`05-data-models.md`](05-data-models.md) |
| S3/MinIO | `PRAXIS_S3_*`, bucket, credenciales | [`10-infrastructure.md`](10-infrastructure.md), [ADR-010](adr/010-s3-minio-document-storage.md) |
| GoCardless / Holded | `PRAXIS_GOCARDLESS_*`, `PRAXIS_HOLDED_*` | [`06-external-apis.md`](06-external-apis.md), [`13-connectors.md`](13-connectors.md) |
| ESIOS | `PRAXIS_ESIOS_API_KEY` (opcional) | [`.env.example`](../.env.example) |

## Docker

La imagen versionada (`Dockerfile`) incluye las librerías de WeasyPrint y Tesseract (`spa+eng`). Los secretos **no** se hornean en la imagen: se inyectan por variables de entorno/secretos de Compose, Kubernetes o el gestor del VPS. Ver [`10-infrastructure.md`](10-infrastructure.md).
