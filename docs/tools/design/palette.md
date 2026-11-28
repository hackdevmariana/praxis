---
estado: v2
version: 1.0.0
tool: design.palette
---

# `design.palette` — Paleta de diseño

## 1. Metadatos

| Campo | Valor |
|---|---|
| Permisos | `design.read` |
| Clasificación | `public` |
| read_only | true |
| idempotent | true |
| requires_confirmation | false |
| Provider | `DesignTemplateRepository` (BD global) |
| Caché | n/a (selección por seed) |
| Perfiles | all |

## 2. Semántica exacta

- Selecciona una plantilla del conjunto filtrado ordenado por `content_hash`.
- `n = int(sha256(seed),16) % total`. Si `seed` falta, se genera `secrets.token_urlsafe(8)` y se devuelve en `data.seed` y `metadata.seed`.
- Filtros: `mood`, `mode`, `contrast` (`aa`/`aaa`/`none`), `exclude_ids`.
- Devuelve roles: `background`, `text`, `primary`, `secondary`, `tertiary`, `border`, `radius`, `shadow`.
- Sin coincidencias: `PROVIDER_UNAVAILABLE`.

## 3. Contrato Pydantic

Input: `seed?`, `mode?`, `mood?`, `contrast?`, `exclude_ids?`.
Output: `template_id`, `seed`, `mode`, `mood`, `palette{...}`, `contrast_ratios{bg_text,...}`.

## 4. Matriz de casos

| Caso | Resultado |
|---|---|
| Seed fijo | misma plantilla/valores |
| Sin seed | seed generado y devuelto |
| Exclude elimina candidato | siguiente índice estable sobre conjunto restante |
| Sin dataset/filtro vacío | `PROVIDER_UNAVAILABLE` |

## 5. Golden cases

- `seed="brand-a"` → respuesta determinista con mismo `template_id`.

## 6. Metadatos de respuesta

`source=design_templates_db`, `source_type=database`, `result_type=design_tokens`, `seed`, `is_estimated=false`.

## 7. Composiciones

Usada por `design.system`. Complementa `design.typography` y `design.layout`.

## 8. Decisiones pendientes

- Decidido: JSON puro, sin HTML/CSS.
- Decidido: paleta por roles.
