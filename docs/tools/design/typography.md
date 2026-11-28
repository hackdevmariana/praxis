---
estado: v2
version: 1.0.0
tool: design.typography
---

# `design.typography` — Tipografía de diseño

## 1. Metadatos

| Campo | Valor |
|---|---|
| Permisos | `design.read` |
| Clasificación | `public` |
| read_only | true |
| idempotent | true |
| requires_confirmation | false |
| Provider | `DesignTemplateRepository` (BD global) |
| Caché | n/a |
| Perfiles | all |

## 2. Semántica exacta

- Selección por seed estable sobre plantillas filtradas por `mood`.
- Devuelve `heading`, `body`, `mono`, `weights`, `scale_ratio`, `fallback_stack`.
- Sin seed: genera y devuelve `metadata.seed`.

## 3. Contrato Pydantic

Input: `seed?`, `mood?`, `exclude_ids?`.
Output: `template_id`, `seed`, `mood`, `typography{heading,body,mono,weights,scale_ratio,fallback_stack}`.

## 4. Matriz de casos

| Caso | Resultado |
|---|---|
| Seed fijo | misma tipografía |
| Sin seed | seed generado |
| Sin coincidencias | `PROVIDER_UNAVAILABLE` |

## 5. Golden cases

- `seed="brand-a"` → tipografía determinista.

## 6. Metadatos de respuesta

`source=design_templates_db`, `result_type=design_tokens`, `seed`.

## 7. Composiciones

Compuesta por `design.system`.

## 8. Decisiones pendientes

- Decidido: JSON puro.
