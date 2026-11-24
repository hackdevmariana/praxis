# ADR-011: Verificación OIDC de tokens bearer

- **Estado:** aceptado
- **Fecha:** 2026-11-24

## Contexto

El MVP usa JWT HS256 local y API keys. La fase v2 requiere integración con IdP externo sin implementar un flujo de login propio en PRAXIS.

## Decisión

- PRAXIS solo **verifica** tokens bearer OIDC/JWT; no implementa login, callbacks ni emisión de tokens OIDC.
- `TokenVerifier` abstrae verificación. `LocalJwtVerifier` mantiene HS256; `OidcVerifier` valida JWT RS256/384/512/ES256 con JWKS (discovery `/.well-known/openid-configuration` o `PRAXIS_OIDC_JWKS_URI`), `iss`, `aud` y `exp`.
- El IdP debe emitir claims requeridas por PRAXIS: `company_id`, `role`, `scopes`. Si faltan, se rechaza fail-closed.
- OIDC se activa con `PRAXIS_OIDC_ISSUER` + `PRAXIS_OIDC_AUDIENCE`; HS256 local sigue por defecto cuando OIDC no está configurado.

## Configuración

`PRAXIS_OIDC_ISSUER`, `PRAXIS_OIDC_AUDIENCE`, `PRAXIS_OIDC_JWKS_URI` (opcional).

## Consecuencias

- Permite Keycloak/IdP externo sin acoplar PRAXIS a flujos OAuth interactivos.
- PRAXIS depende de la disponibilidad del JWKS/discovery del IdP para validar tokens OIDC.
- No hay endpoints `/auth/login`; la obtención de tokens es responsabilidad del cliente/IdP.
