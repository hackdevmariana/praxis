import asyncio

from fastapi.testclient import TestClient

from app.audit import InMemoryExecutionLogStore
from app.auth import AuthSettings
from app.context import ToolContext
from channels.format import format_response
from channels.gateway import route_and_execute
from channels.main import create_gateway_app
from channels.models import IntentDefinition, RouteStatus

CTX = ToolContext(request_id="test", scopes=frozenset({"*"}))


def test_route_and_execute_vat() -> None:
    response = asyncio.run(route_and_execute("¿cuánto es el IVA de 1500?", CTX))

    assert response.status is RouteStatus.routed
    assert response.tool == "finance.vat"
    assert response.envelope is not None
    assert response.envelope["success"] is True
    assert response.envelope["data"]["total_amount"] == "1815.00"
    assert response.envelope["metadata"]["source"] == "deterministic"


def test_clarify_does_not_execute() -> None:
    response = asyncio.run(route_and_execute("¿cuánto es el IVA?", CTX))

    assert response.status is RouteStatus.clarify
    assert response.envelope is None
    assert response.message is not None
    assert "Falta información" in response.message


def test_format_response_uses_data_only() -> None:
    response = asyncio.run(route_and_execute("¿cuánto es el IVA de 1500?", CTX))

    text = format_response(response)

    assert "IVA" in text
    assert "1.500,00" in text
    assert "1.815,00" in text


def test_gateway_endpoint_uses_gateway_channel() -> None:
    log_store = InMemoryExecutionLogStore()
    app = create_gateway_app(AuthSettings(required=False), execution_log_store=log_store)

    with TestClient(app) as client:
        result = client.post(
            "/api/gateway/v1/messages",
            json={"message": "¿cuánto es el IVA de 1500?"},
        )

    assert result.status_code == 200
    body = result.json()
    assert body["status"] == "routed"
    assert body["tool"] == "finance.vat"
    assert body["text"]
    assert log_store.records[0].channel == "gateway"


def test_ambiguous_intent_does_not_execute() -> None:
    intents = (
        IntentDefinition(
            "custom.one",
            "Uno",
            "finance.vat",
            {},
            (),
            ("consulta datos",),
            (),
        ),
        IntentDefinition(
            "custom.two",
            "Dos",
            "finance.vat",
            {},
            (),
            ("consulta datos",),
            (),
        ),
    )

    response = asyncio.run(route_and_execute("consulta datos", CTX, intents=intents))

    assert response.status is RouteStatus.clarify
    assert response.envelope is None
    assert "No estoy seguro" in (response.message or "")


def test_unavailable_tool_does_not_execute() -> None:
    intents = (
        IntentDefinition(
            "custom.missing",
            "Herramienta inexistente",
            "missing.tool",
            {},
            (),
            ("haz algo",),
            ("^haz algo$",),
        ),
    )

    response = asyncio.run(route_and_execute("haz algo", CTX, intents=intents))

    assert response.status is RouteStatus.routed
    assert response.envelope is None
    assert response.message == "La herramienta seleccionada no está disponible."


def test_invalid_extracted_params_return_error_envelope() -> None:
    intents = (
        IntentDefinition(
            "custom.bad",
            "IVA con parámetros inválidos",
            "finance.vat",
            {"amount": "no-es-un-numero"},
            (),
            ("calcula mal",),
            ("^calcula mal$",),
        ),
    )

    response = asyncio.run(route_and_execute("calcula mal", CTX, intents=intents))

    assert response.status is RouteStatus.routed
    assert response.params == {"amount": "no-es-un-numero"}
    assert response.envelope is not None
    assert response.envelope["success"] is False
    assert response.message == "Los parámetros extraídos no son válidos."


def test_gateway_endpoint_does_not_execute_unknown_intent() -> None:
    app = create_gateway_app(AuthSettings(required=False))

    with TestClient(app) as client:
        result = client.post(
            "/api/gateway/v1/messages",
            json={"message": "dime un chiste"},
        )

    assert result.status_code == 200
    body = result.json()
    assert body["status"] == "unrouted"
    assert body["envelope"] is None
