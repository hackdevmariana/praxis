# ADR-013: Ingesta offline de plantillas de diseño con LLM local

- **Estado:** aceptado
- **Fecha:** 2026-11-24

## Contexto

Para poblar el dataset de diseño se necesitan extraer colores, tipografías y estructura desde plantillas (zips con CSS/HTML). El parsing determinista cubre valores medibles, pero la clasificación semántica (mood, tipo de página, normalización de secciones) se beneficia de un modelo local. Las tools MCP no deben usar LLM en runtime.

## Decisión

- La extracción LLM ocurre **solo offline** en `scripts/ingest_design_templates.py`; las tools `design.*` no invocan LLM.
- Detección de LLM: `ollama list`. Si no hay modelos o `ollama` no está en PATH, o se pasa `--no-llm`, el script usa **solo regex/heurística**.
- Si hay modelos, modo **híbrido**: regex pre-parsea hechos medibles; el LLM refina `mood`, `page_type`, roles ambiguos y normalización de secciones. Orden de modelos: familia `qwen3-coder`, luego `devstral`; desempate lexicográfico dentro de familia.
- Invocación LLM: Ollama directo `POST http://localhost:11434/api/chat` con `format:"json"`. La salida se valida con Pydantic; si falla, fallback a resultado determinista con warning.
- El script recibe `--input-dir`, procesa zips recursivamente, protege contra zip-slip, es idempotente por `content_hash`, y borra el zip **solo** con `--delete-zip` y **solo** tras escritura exitosa en BD.
- Licencias/procedencia legal de plantillas: responsabilidad del usuario que ejecuta el script; el script no valida licencias.

## Consecuencias

- El dataset puede crecer por lotes sin coste de tokens cloud.
- El runtime MCP sigue determinista y sin dependencia de LLM.
- La calidad semántica mejora con modelo local, pero no es obligatoria.
