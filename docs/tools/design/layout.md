---
estado: v2
version: 1.0.0
tool: design.layout
---

# `design.layout` — Estructura de página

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

- Devuelve estructura **normalizada** (D10), no HTML.
- `SectionKind`: `navbar, hero, logo_strip, features, how_it_works, pricing, testimonials, stats, team, gallery, faq, cta, contact, sidebar, breadcrumbs, footer`.
- `sections` ordenadas de arriba a abajo; lo no mapeable se conserva en `raw_sections`.
- Selección por seed estable con filtro `page_type`.

## 3. Contrato Pydantic

Input: `seed?`, `page_type?`, `exclude_ids?`.
Output: `template_id`, `seed`, `page_type`, `sections[{kind,purpose,elements}]`, `raw_sections?`.

## 4. Matriz de casos

| Caso | Resultado |
|---|---|
| Seed fijo | misma estructura |
| `page_type=landing` | solo plantillas landing |
| Sección desconocida | va a `raw_sections` |
| Sin coincidencias | `PROVIDER_UNAVAILABLE` |

## 5. Golden cases

- `seed="brand-a", page_type="landing"` → estructura determinista.

## 6. Metadatos de respuesta

`source=design_templates_db`, `result_type=design_layout`, `seed`.

## 7. Composiciones

Compuesta por `design.system`.

## 8. Decisiones pendientes

- Decidido: taxonomía normalizada + `raw_sections`.
