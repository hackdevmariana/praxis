from dataclasses import replace
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from starlette.routing import Mount

from app.audit import ExecutionLogStore
from app.auth import ApiKeyStore, AuthSettings, current_context
from app.idempotency import IdempotencyStore
from app.main import create_app
from app.tenancy import ToolAccessPolicy
from channels.config import RoutingSettings
from channels.format import format_response
from channels.gateway import route_and_execute
from channels.schemas import GatewayRequest
from channels.semantic import SemanticRouter, build_semantic_router


def add_gateway_routes(
    app: FastAPI,
    *,
    routing: RoutingSettings | None = None,
    semantic: SemanticRouter | None = None,
) -> None:
    settings = routing if routing is not None else RoutingSettings.from_env()
    router = semantic if semantic is not None else build_semantic_router(settings)

    @app.post(
        "/api/gateway/v1/messages",
        tags=["gateway"],
        operation_id="gateway_message",
        response_model=None,
    )
    async def gateway_message(payload: GatewayRequest, request: Request) -> dict[str, Any]:
        context = current_context()
        if context is None:
            raise HTTPException(status_code=401, detail="authentication_required")

        response = await route_and_execute(
            payload.message,
            replace(context, channel="gateway"),
            routing=settings,
            semantic=router,
        )
        body = response.model_dump()
        body["text"] = format_response(response, tone=payload.tone, language=payload.language)
        return body

    mounts = [route for route in app.routes if isinstance(route, Mount) and route.path in {"", "/"}]
    for mount in mounts:
        app.routes.remove(mount)
        app.routes.append(mount)


def create_gateway_app(
    settings: AuthSettings | None = None,
    api_key_store: ApiKeyStore | None = None,
    tool_access_policy: ToolAccessPolicy | None = None,
    execution_log_store: ExecutionLogStore | None = None,
    idempotency_store: IdempotencyStore | None = None,
    database_url: str | None = None,
    routing: RoutingSettings | None = None,
    semantic: SemanticRouter | None = None,
) -> FastAPI:
    app = create_app(
        settings,
        api_key_store,
        tool_access_policy,
        execution_log_store,
        idempotency_store,
        database_url,
    )
    add_gateway_routes(app, routing=routing, semantic=semantic)
    return app


app = create_gateway_app()
