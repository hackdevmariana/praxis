---
estado: v2
version: 1.0.0
tool: design.system
---

# `design.system` — Sistema de diseño compuesto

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

- Realiza **una sola selección** de plantilla y deriva paleta, tipografía y estructura de la misma plantilla (D9).
- `brand_key`, si se proporciona, se usa como seed estable para coherencia de grupo.
- Si falta seed y brand_key, genera seed y lo devuelve.
- Devuelve JSON puro; sin HTML/CSS.

## 3. Contrato Pydantic

Input: `seed?`, `brand_key?`, `mode?`, `mood?`, `page_type?`, `contrast?`, `exclude_ids?`.
Output: `template_id`, `seed`, `mode`, `mood`, `page_type`, `palette`, `typography`, `structure`, `raw_sections?`.

## 4. Matriz de casos

| Caso | Resultado |
|---|---|
| `brand_key` fijo | misma plantilla en llamadas repetidas |
| `seed` fijo | mismo resultado |
| Sin seed/brand_key | aleatorio por llamada, seed devuelto |
| Sin coincidencias | `PROVIDER_UNAVAILABLE` |

## 5. Golden cases

- `brand_key="acme"` → tokens deterministas.

## 6. Metadatos de respuesta

`source=design_templates_db`, `result_type=design_system`, `seed`, `brand_key?`.

## 7. Composiciones

Compone conceptualmente `design.palette`, `design.typography`, `design.layout` con una selección única.

## 8. Decisiones pendientes

- Decidido: tool única con una query/selección (no pipeline).
