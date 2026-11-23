from dataclasses import replace

from pydantic import ValidationError

from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.execution import error_envelope, execute_by_name
from app.registry import registry
from channels.config import RoutingSettings
from channels.models import (
    ExecutionMethod,
    IntentDefinition,
    RouteDecision,
    RouteStatus,
)
from channels.router import route
from channels.schemas import FallbackToolSpec, GatewayResponse, LlmFallback
from channels.semantic import SemanticRouter

_FALLBACK_INSTRUCTION = (
    "No se encontró una herramienta determinista para este mensaje. "
    "Selecciona una herramienta de solo lectura de este catálogo y vuelve a enviar la petición."
)


def _clarification(decision: RouteDecision) -> str:
    if decision.status is RouteStatus.unrouted:
        return "No he encontrado una herramienta para esa petición."
    if decision.reason == "ambiguous":
        return "No estoy seguro de la intención. Puedes reformular la petición?"
    if decision.missing_entities:
        return f"Falta información: {', '.join(decision.missing_entities)}."
    return "Necesito más información para continuar."


def _fallback_catalog() -> LlmFallback:
    tools = [
        FallbackToolSpec(
            name=spec.name,
            description=spec.description,
            input_schema=spec.input_schema(),
        )
        for spec in registry.all()
        if spec.read_only and not spec.requires_confirmation
    ]
    return LlmFallback(
        mode="client_harness",
        instruction=_FALLBACK_INSTRUCTION,
        tools=tools,
    )


async def route_and_execute(
    message: str,
    ctx: ToolContext,
    *,
    intents: tuple[IntentDefinition, ...] | None = None,
    routing: RoutingSettings | None = None,
    semantic: SemanticRouter | None = None,
) -> GatewayResponse:
    settings = routing if routing is not None else RoutingSettings.from_env()
    decision = route(message, intents, semantic=semantic)
    if decision.status is RouteStatus.unrouted and settings.fallback_enabled:
        decision = replace(
            decision,
            execution_method=ExecutionMethod.llm,
            reason="llm_fallback_required",
        )

    response = GatewayResponse(
        request_id=ctx.request_id,
        status=decision.status,
        intent=decision.intent,
        tool=decision.tool,
        params=decision.params,
        confidence=decision.confidence,
        execution_method=decision.execution_method,
        match_method=decision.match_method.value if decision.match_method else None,
        matched_example=decision.matched_example,
        missing_entities=list(decision.missing_entities),
        reason=decision.reason,
    )

    if decision.status is not RouteStatus.routed:
        if decision.reason == "llm_fallback_required":
            response.fallback = _fallback_catalog()
            response.message = (
                "No he encontrado una herramienta determinista. "
                "Selecciona una herramienta disponible y vuelve a enviar la petición."
            )
        else:
            response.message = _clarification(decision)
        return response

    try:
        spec = registry.get(decision.tool or "")
    except KeyError:
        response.message = "La herramienta seleccionada no está disponible."
        return response

    try:
        payload = spec.input_model.model_validate(decision.params or {})
    except ValidationError as error:
        tool_error = ToolError(
            ErrorCode.INVALID_PARAMS,
            "Los parámetros extraídos no son válidos.",
            details={"errors": error.errors()},
        )
        response.envelope = error_envelope(spec, tool_error)
        response.message = tool_error.message
        return response

    gateway_ctx = replace(ctx, channel="gateway")
    response.envelope = await execute_by_name(spec.name, payload, gateway_ctx)
    return response
