# ADR-009: Semantic-router local y delegación LLM en el gateway

- **Estado:** aceptado
- **Fecha:** 2026-11-23

## Contexto

El gateway determinista de `channels/` resuelve frases frecuentes con regex y fuzzy, pero no cubre paráfrasis nuevas ni peticiones fuera de las intenciones declaradas. Añadir un LLM server-side para esos casos aumentaría coste, latencia y superficie de datos enviados a terceros. El LLM del arnés del cliente ya sabe seleccionar tools MCP y paga sus propios tokens.

## Decisión

El gateway incorpora un nivel semántico local y opcional basado en `fastembed` con `intfloat/multilingual-e5-small`. El modelo se registra como modelo custom ONNX porque no está en el registro nativo de `fastembed`; si falla, se usa el modelo multilingüe soportado `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`. La similitud es coseno sobre embeddings de `examples`, con prefijos E5 `query:` y `passage:`, umbral inicial `0,78` y margen `0,02`.

Cuando no hay coincidencia y `PRAXIS_GATEWAY_LLM_FALLBACK=delegated`, la respuesta marca `reason: "llm_fallback_required"` y devuelve un bloque `fallback` con nombre, descripción y JSON Schema de las tools de solo lectura. El servidor no llama a ningún LLM, no ejecuta ninguna tool en este caso y no envía mensajes ni credenciales al catálogo.

Ambos niveles son opt-in y fail-closed. Si `fastembed` no está instalado, el modelo no se puede cargar o el embedder falla, el router sigue funcionando con regex y fuzzy. Las tools con efectos o que requieren confirmación no entran en el catálogo fallback.

## Consecuencias

- El despliegue base no descarga modelos ni añade dependencias pesadas: `fastembed` vive en el extra opcional `gateway`.
- Las paráfrasis pueden resolverse sin tokens de LLM cuando el modelo está activado.
- El coste de la delegación lo asume el arnés del cliente, que ya posee el catálogo MCP y decide la siguiente llamada.
- El umbral semántico y el margen requieren calibración con evals reales; los valores iniciales son conservadores.
- La respuesta `unrouted` con fallback es más grande, por lo que la delegación debe activarse solo cuando el consumidor pueda usar el catálogo.
- La mensajería (webhooks WhatsApp/Telegram) queda fuera de alcance: PRAXIS es un MCP y la comunicación con el usuario la hace el agente/cliente.
