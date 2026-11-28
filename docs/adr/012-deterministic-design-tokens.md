# ADR-012: Tokens de diseño deterministas con seed

- **Estado:** aceptado
- **Fecha:** 2026-11-24

## Contexto

PRAXIS necesita exponer combinaciones de paleta, tipografía y estructura para reducir el "AI slop" en webs/apps generadas por agentes. El core es determinista (ADR-002) y la regla de formateo indica "Sin aleatoriedad en producción" (`docs/08-formatting.md`). Al mismo tiempo, el usuario quiere variedad cuando no fija una semilla.

## Decisión

- Las tools `design.*` devuelven JSON puro (tokens y estructura), nunca HTML/CSS de UI.
- La selección de plantilla usa un índice estable: `n = int(sha256(seed), 16) % total` sobre el conjunto filtrado ordenado por `content_hash`.
- `seed` es opcional. Si se proporciona, se usa tal cual y se devuelve en la salida/metadata. Si no se proporciona, el servidor genera `secrets.token_urlsafe(8)`, lo usa y lo devuelve en `metadata.seed`. La llamada sin seed es aleatoria por selección de semilla, pero el resultado es reproducible dado el seed devuelto.
- `brand_key` permite fijar coherencia de grupo: se deriva como seed estable para que todas las webs de un mismo grupo compartan tokens.
- `exclude_ids` evita repetir plantillas ya usadas.
- Dataset vacío o sin coincidencias filtradas: `PROVIDER_UNAVAILABLE`/error estable fail-closed según contrato de la tool.

## Consecuencias

- Se documenta una excepción acotada a "sin aleatoriedad en producción": la aleatoriedad se limita a la generación de semilla; el resultado es determinista dado el seed.
- El cliente/agente genera el HTML/CSS final; PRAXIS solo aporta tokens/estructura.
- La coherencia de `design.system` se garantiza seleccionando una sola plantilla por invocación.
