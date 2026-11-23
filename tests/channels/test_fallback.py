import asyncio

from fastapi.testclient import TestClient

from app.auth import AuthSettings
from app.context import ToolContext
from app.registry import registry
from channels.config import RoutingSettings
from channels.gateway import route_and_execute
from channels.main import create_gateway_app
from channels.models import ExecutionMethod, RouteStatus

CTX = ToolContext(request_id="test-fallback", scopes=frozenset({"*"}))


def test_fallback_is_disabled_by_default() -> None:
    response = asyncio.run(route_and_execute("dime un chiste", CTX))

    assert response.status is RouteStatus.unrouted
    assert response.reason == "none"
    assert response.execution_method is None
    assert response.fallback is None
    assert response.envelope is None


def test_fallback_returns_read_only_catalog() -> None:
    routing = RoutingSettings(llm_fallback="delegated")

    response = asyncio.run(route_and_execute("dime un chiste", CTX, routing=routing))

    assert response.status is RouteStatus.unrouted
    assert response.reason == "llm_fallback_required"
    assert response.execution_method is ExecutionMethod.llm
    assert response.envelope is None
    assert response.fallback is not None
    assert response.fallback.mode == "client_harness"
    assert response.fallback.tools

    for item in response.fallback.tools:
        spec = registry.get(item.name)
        assert spec.read_only is True
        assert spec.requires_confirmation is False
        assert item.input_schema["type"] == "object"


def test_fallback_endpoint_returns_catalog_without_execution() -> None:
    app = create_gateway_app(
        AuthSettings(required=False),
        routing=RoutingSettings(llm_fallback="delegated"),
    )

    with TestClient(app) as client:
        result = client.post(
            "/api/gateway/v1/messages",
            json={"message": "dime un chiste"},
        )

    assert result.status_code == 200
    body = result.json()
    assert body["status"] == "unrouted"
    assert body["execution_method"] == "llm"
    assert body["fallback"]["mode"] == "client_harness"
    assert body["fallback"]["tools"]
    assert body["envelope"] is None
