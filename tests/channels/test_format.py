from typing import Any

from channels.format import format_response
from channels.models import RouteStatus
from channels.schemas import GatewayResponse


def _response(
    tool: str | None,
    data: dict[str, Any] | None,
    *,
    params: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> GatewayResponse:
    envelope = None
    if data is not None:
        envelope = {"data": data, "metadata": metadata or {}}
    return GatewayResponse(
        request_id="test",
        status=RouteStatus.routed,
        tool=tool,
        params=params,
        envelope=envelope,
    )


def test_format_datetime_today() -> None:
    response = _response("datetime.calc", {"date": "2026-11-22", "operation": "today"})
    assert format_response(response) == "Hoy es 22 de noviembre de 2026."


def test_format_datetime_weekday() -> None:
    response = _response(
        "datetime.calc",
        {"date": "2026-11-22", "weekday_name": "domingo"},
    )
    assert format_response(response) == "El 22 de noviembre de 2026 es domingo."


def test_format_datetime_without_weekday_name() -> None:
    response = _response("datetime.calc", {"date": "2026-11-22"})
    assert format_response(response) == "Fecha: 22 de noviembre de 2026."


def test_format_validation() -> None:
    response = _response(
        "validate.email_phone",
        {"email_valid": True, "phone_valid": False},
    )
    assert format_response(response) == "Email válido; Teléfono no válido."


def test_format_validation_without_data() -> None:
    response = _response("validate.email_phone", {})
    assert format_response(response) == "No se pudo validar el dato."


def test_format_units_convert_uses_original_value() -> None:
    response = _response(
        "units.convert",
        {"value": "3.106855961", "to_unit": "mi", "dimension": "[length]"},
        params={"value": "5", "from_unit": "km"},
    )
    text = format_response(response)

    assert text.startswith("5 km = 3,106855961 mi")


def test_format_generic_data_filters_currency() -> None:
    response = _response("custom.tool", {"total": "10", "currency": "EUR"})
    assert format_response(response) == "total: 10"


def test_format_empty_data() -> None:
    assert format_response(_response("custom.tool", {})) == ""


def test_format_warnings_and_legal_disclaimer() -> None:
    response = _response(
        "custom.tool",
        {"total": "10"},
        metadata={"warnings": ["dato parcial"], "legal_disclaimer_required": True},
    )
    text = format_response(response)

    assert "Avisos: dato parcial." in text
    assert "no constituye asesoramiento" in text


def test_format_without_envelope_uses_message() -> None:
    response = GatewayResponse(
        request_id="test",
        status=RouteStatus.clarify,
        message="Falta información.",
    )
    assert format_response(response) == "Falta información."


def test_format_without_envelope_or_message() -> None:
    response = GatewayResponse(request_id="test", status=RouteStatus.unrouted)
    assert format_response(response) == "No he podido procesar la petición."
