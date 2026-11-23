---
estado: v2
version: 0.1.0
---

# Enrutamiento y capa de canal

> **Estado: v2.** En el MVP, el enrutamiento lo hace el LLM del arnés del cliente al seleccionar una tool MCP. La capa de canal externa y el artefacto `intents.yaml` no forman parte de `praxis-core`; desde v0.1.0 existe una implementación determinista en `channels/` con regex, fuzzy, semantic-router opcional y delegación al arnés.

## Principio

`praxis-core` **no enruta**. Recibe una tool ya elegida y argumentos tipados. El enrutamiento (entender una frase y decidir qué tool ejecutar) vive en la **capa de canal**, que es externa y opcional.

Esto permite dos modos de uso:

| Modo | Quién enruta | Cuándo |
|---|---|---|
| **MCP (recomendado)** | El LLM del arnés del cliente | Producción general; paga tokens el cliente |
| **Gateway determinista** | regex / `rapidfuzz` / semantic-router | Bots WhatsApp/Telegram con peticiones triviales; ahorra tokens |

## Gateway determinista (v2)

Objetivo: resolver sin LLM las peticiones frecuentes y de bajo riesgo ("¿precio de la luz hoy?", "¿cuánto es el IVA de 1500?", "¿qué tiempo hará mañana en Logroño?").

**Implementado en v0.1.0:** capa `channels/` separada de `praxis-core`, con `intents.yaml`, normalización, extracción de entidades, router regex → fuzzy → semantic opcional, fallback de delegación al arnés y endpoint `POST /api/gateway/v1/messages`. Las intenciones de esta tanda son solo de lectura: `datetime.today`, `datetime.weekday`, `finance.vat_add`, `validation.email_phone` y `units.convert`. Los webhooks de WhatsApp/Telegram siguen pendientes.

Flujo:

```txt
mensaje
  → normalización (Unidecode, minúsculas, limpieza)
  → detección de intención (regex → fuzzy → semantic opcional)
  → extracción de entidades (fechas con dateparser, importes, unidades y contactos; municipios pendiente)
  → invocación de praxis-core (tool + parámetros)
  → formateo (formatters con Babel)
  → respuesta al canal
```

Si la confianza es baja o no hay intención, el gateway pide aclaración o devuelve `unrouted`. Si la delegación está activada, `unrouted` incluye un catálogo de tools de solo lectura para que el LLM del arnés elija y vuelva a llamar al core.

### Implementación actual

- `channels/loader.py` carga `intents.yaml` con `yaml.safe_load` y valida esquemas con Pydantic.
- `channels/router.py` prueba patrones regex con `re.fullmatch`; si no hay coincidencia, usa `rapidfuzz.fuzz.token_sort_ratio` con umbral `0,85` y margen de desempate `0,02`; solo si fuzzy falla consulta el router semántico inyectado.
- `channels/semantic.py` usa `fastembed` de forma opcional y local con `intfloat/multilingual-e5-small` (registro custom ONNX; respaldo multilingüe nativo), prefijos E5 `query:`/`passage:` y similitud coseno. Si el modelo falta o falla, el nivel semántico se desactiva sin afectar al router.
- Las entidades se extraen sobre el texto original: fechas con `dateparser`, importes con normalización de separadores, decimales, unidades y datos de contacto.
- `RouteDecision` expone `status` (`routed`, `clarify`, `unrouted`), `intent`, `tool`, `params`, `confidence`, `execution_method`, `match_method`, `matched_example`, `missing_entities` y `reason`.
- Solo se ejecuta la tool cuando `status == "routed"`; las decisiones ejecutadas usan `execution_method: "deterministic"` o `"semantic"`.
- Si `status == "unrouted"` y `PRAXIS_GATEWAY_LLM_FALLBACK=delegated`, la respuesta incluye `reason: "llm_fallback_required"`, `execution_method: "llm"` y un bloque `fallback` con el catálogo de tools de solo lectura. El gateway **no** llama a ningún LLM y **no** ejecuta nada en este caso.
- Todas las intenciones configuradas son `read_only: true` y el catálogo fallback excluye cualquier tool con efectos o que requiera confirmación.

Arranque del gateway:

```bash
uv run uvicorn channels.main:app --reload --port 8001
curl -X POST http://127.0.0.1:8001/api/gateway/v1/messages \
  -H "Content-Type: application/json" \
  -d '{"message":"¿cuánto es el IVA de 1500?"}'
```

La respuesta incluye los campos de enrutamiento y la tool envelope. El gateway se apoya en `app.main.create_app`, por lo que hereda autenticación, toolsets, idempotencia, auditoría y el endpoint MCP.

El nivel semántico y la delegación son opt-in. Instala el extra e activa las variables antes de arrancar:

```bash
uv sync --extra gateway
PRAXIS_ROUTING_SEMANTIC=fastembed \
PRAXIS_GATEWAY_LLM_FALLBACK=delegated \
uv run uvicorn channels.main:app --reload --port 8001
```

## Normalización

1. **Unicode/acentos:** `Unidecode` ("Barcelóna" → "barcelona").
2. **Mayúsculas/minúsculas y espacios:** colapsar y recortar.
3. **Sinónimos:** diccionario por intención ("iva", "impuesto", "vat").
4. **Números y monedas:** normalizar separadores (`1.500,50 €`).
5. **Fechas:** `dateparser` con `languages=["es","en"]`, `TIMEZONE="Europe/Madrid"`, `RETURN_AS_TIMEZONE_AWARE=True`.
6. **Municipios:** `rapidfuzz` contra el dataset de 8.131 municipios con código INE. *(Pendiente.)*

En la implementación actual, coincidencia regex = `1,0`; fuzzy usa `token_sort_ratio >= 0,85`; semantic usa similitud coseno con umbral `0,78` y margen `0,02`, ambos configurables. Una diferencia menor que `0,02` entre intenciones distintas se trata como ambigüedad y no se enruta.

## `intents.yaml`

Artefacto **compartido** (no código de core) que describe las intenciones enroutables y su correspondencia con tools. Sirve al gateway y, en el futuro, a la generación de ejemplos para el catálogo MCP.

```yaml
version: 1

datetime:
  today:
    description: Obtener la fecha actual.
    tool: datetime.calc
    params:
      operation: today
    requires: []
    examples:
      - "¿qué día es hoy?"
      - "dime la fecha de hoy"
    patterns:
      - "^(que dia es hoy|dime la fecha de hoy|fecha de hoy)$"

finance:
  vat_add:
    description: Calcular el IVA de una cantidad.
    tool: finance.vat
    params:
      operation: add
      rate: "21"
      currency: EUR
    requires:
      - name: amount
        param: amount
        kind: money
        prompt: "Indica el importe"
    examples:
      - "¿cuánto es el IVA de 1500?"
      - "súmale el 21% a 300"
    patterns:
      - "^(cuanto es el iva de .*|anade iva a .*)$"
```

Los dominios `weather`, `geo`, `currency` y los municipios forman parte del diseño, pero aún no están en el archivo implementado.

Reglas del artefacto:

- Una intención puede mapear a una tool con parámetros fijos o variables.
- Declara las entidades requeridas (`requires`).
- Los `examples` son frases de referencia para fuzzy/semantic-router y para tests.
- No contiene lógica de ejecución: el gateway lo interpreta.

## Detección por niveles (v2)

1. **Regex exacta:** patrones de alta confianza y coste mínimo. *(Implementado; `1,0`.)*
2. **Fuzzy (`rapidfuzz`):** similitud contra ejemplos y vocabulario. *(Implementado para ejemplos; municipios pendiente; `0,85`.)*
3. **Semantic-router:** embeddings locales con `fastembed` e `intfloat/multilingual-e5-small` para paráfrasis. *(Implementado como opt-in; `0,78`.)*
4. **Fallback LLM:** el gateway devuelve un catálogo de tools al arnés; la selección y la nueva llamada las hace el LLM del cliente. *(Implementado como opt-in; sin llamada server-side.)*

Los niveles 1 y 2 registran `execution_method: "deterministic"`; el nivel 3 registra `"semantic"`. El nivel 4 marca `execution_method: "llm"` solo como traza de la delegación: no hay ejecución en el servidor y `envelope` es `null`.

Variables del nivel 3: `PRAXIS_ROUTING_SEMANTIC`, `PRAXIS_ROUTING_EMBEDDING_MODEL`, `PRAXIS_ROUTING_SEMANTIC_THRESHOLD`, `PRAXIS_ROUTING_SEMANTIC_TIE_MARGIN` y `PRAXIS_ROUTING_EMBEDDING_CACHE_DIR`. Variable del nivel 4: `PRAXIS_GATEWAY_LLM_FALLBACK`.

## Riesgos y reglas

- **No** usar `dateparser` para cálculos de negocio: solo para extraer fechas de mensajes; los cálculos usan `datetime.calc` con fechas ya normalizadas.
- **No** aleatorizar plantillas en producción (ver [`08-formatting.md`](08-formatting.md)).
- Toda respuesta del gateway debe poder trazarse a una ejecución de `praxis-core` con su `request_id`.
- El gateway nunca implementa cálculos propios: solo enruta, extrae entidades y formatea.

## Qué NO entra en el MVP

- `intents.yaml`, regex, fuzzy, semantic-router y formatters de canal.
- El MVP se limita al modo MCP: el LLM del cliente selecciona la tool.

El diseño se mantiene documentado para no acoplar el core y para que la comunidad pueda construir gateways sin tocar `praxis-core`.
