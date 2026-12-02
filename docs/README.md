---
estado: MVP
version: 0.1.0
---

# Índice de documentación

Punto de entrada único de la documentación de PRAXIS. El alcance canónico del MVP está en [`02-mvp-scope.md`](02-mvp-scope.md).

## Documentación base

| Documento | Contenido |
|---|---|
| [`00-overview.md`](00-overview.md) | Visión, propósito y límites del producto. |
| [`01-architecture.md`](01-architecture.md) | Verticales, capas y flujo de ejecución. |
| [`02-mvp-scope.md`](02-mvp-scope.md) | Alcance MVP, herramientas y criterios de corte. |
| [`03-tools-catalog.md`](03-tools-catalog.md) | Catálogo de las 21 herramientas del MVP. |
| [`04-routing.md`](04-routing.md) | Capa de canal, `intents.yaml`, gateway determinista, semantic-router y delegación (v2). |
| [`05-data-models.md`](05-data-models.md) | Dominios, modelos y RLS. |
| [`06-external-apis.md`](06-external-apis.md) | Proveedores, límites y fallbacks. |
| [`07-security.md`](07-security.md) | Autenticación, multi-tenancy, GDPR y auditoría. |
| [`08-formatting.md`](08-formatting.md) | Sobre de respuesta, metadatos y formateador del gateway. |
| [`09-mcp.md`](09-mcp.md) | Especificación MCP, errores e idempotencia. |
| [`10-infrastructure.md`](10-infrastructure.md) | Stack, despliegue y observabilidad. |
| [`11-success-metrics.md`](11-success-metrics.md) | Métricas de éxito del MVP. |
| [`12-legal-notes.md`](12-legal-notes.md) | Notas legales de España (borrador). |
| [`13-connectors.md`](13-connectors.md) | Conectores e integraciones. |
| [`14-knowledge-governance.md`](14-knowledge-governance.md) | Curación, vigencia y citas. |
| [`15-testing-and-evals.md`](15-testing-and-evals.md) | Tests, propiedades y evaluaciones de routing. |
| [`16-tool-authoring.md`](16-tool-authoring.md) | Guía para crear herramientas. |
| [`17-versioning.md`](17-versioning.md) | Versionado, deprecación y cambios incompatibles. |
| [`18-secrets-and-binaries.md`](18-secrets-and-binaries.md) | Provisión por entorno de secretos y binarios de sistema. |

## Decisiones y especificaciones

- [ADRs](adr/README.md) — decisiones de arquitectura ADR-001 a ADR-013.
- [Especificaciones de tools](tools/README.md) — 55 specs: 21 MVP, 34 v2 (34 implementadas) y 0 backlog.
- [Scripts](../scripts/README.md) — utilidades de desarrollo, datos y despliegue local.

## Estado

Catálogo implementado: 55 tools y 55 specs. El routing determinista está en `channels/` con 9 intenciones de solo lectura, semantic-router opcional y delegación al arnés sin llamada server-side.

El tablero de ejecución vivo está en [`../TODO.md`](../TODO.md), el resumen para usuarios en [`../README.md`](../README.md), el historial en [`../CHANGELOG.md`](../CHANGELOG.md) y la licencia en [`../LICENSE`](../LICENSE).
