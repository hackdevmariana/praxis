# ADR-010: Almacenamiento de documentos en S3/MinIO

- **Estado:** aceptado
- **Fecha:** 2026-11-24

## Contexto

ADR-005 fijó almacenamiento local en VPS para el MVP. La fase v2 S3/MinIO estaba pendiente para permitir despliegues stateless, URLs firmadas y cifrado en reposo gestionado.

## Decisión

- Añadir adaptador `s3` para `DocumentStore`, `DocumentRepository` y `ArtifactStore` (`app/providers/s3_document_adapters.py`), seleccionable por `PRAXIS_DOCUMENTS_ADAPTER=s3`.
- Persistir en S3 todo el estado documental: blobs `<company_uuid>/<document_id>.<ext>`, secuencias `sequences/<key>.json` e índice `documents.json`.
- Usar escrituras condicionales con ETag/`IfMatch` y reintento para secuencias e índice; mapear conflictos a `CONFLICT`.
- Generar URLs firmadas con `generate_presigned_url` y TTL configurable (`PRAXIS_S3_SIGNED_URL_TTL_SECONDS`).
- Soportar cifrado server-side opcional vía `PRAXIS_S3_SERVER_SIDE_ENCRYPTION`.
- Las tools de documentos no cambian (ADR-005); solo cambia el adaptador inyectado.

## Configuración

`PRAXIS_S3_BUCKET`, `PRAXIS_S3_ENDPOINT_URL`, `PRAXIS_S3_REGION`, `PRAXIS_S3_ACCESS_KEY_ID`, `PRAXIS_S3_SECRET_ACCESS_KEY`, `PRAXIS_S3_FORCE_PATH_STYLE`, `PRAXIS_S3_SIGNED_URL_TTL_SECONDS`, `PRAXIS_S3_SERVER_SIDE_ENCRYPTION`.

## Consecuencias

- Permite MinIO/S3 compatible y despliegues sin disco local compartido.
- El índice JSON en S3 es suficiente para el volumen MVP; si crece, migrar índice a DB manteniendo blobs en S3.
- Credenciales S3 son secretos de infraestructura; no se exponen por tools.
