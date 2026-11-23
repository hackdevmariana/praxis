from datetime import date
from decimal import Decimal
from typing import Any, cast

from babel.dates import format_date
from babel.numbers import format_currency, format_decimal

from channels.schemas import GatewayResponse

_LOCALE = "es_ES"
_DISCLAIMER = (
    "Esta información es orientativa y no constituye asesoramiento jurídico, "
    "fiscal ni laboral. Verifique con un profesional."
)


def _money(value: Any, currency: Any) -> str:
    return format_currency(Decimal(str(value)), str(currency), locale=_LOCALE)


def _number(value: Any) -> str:
    return format_decimal(
        Decimal(str(value)),
        format="#,##0.######",
        decimal_quantization=False,
        locale=_LOCALE,
    )


def _format_data(
    tool: str | None,
    data: dict[str, Any],
    params: dict[str, Any] | None = None,
) -> str:
    if tool == "datetime.calc":
        current = date.fromisoformat(str(data["date"]))
        when = format_date(current, format="long", locale=_LOCALE)
        if data.get("operation") == "today":
            return f"Hoy es {when}."
        weekday = data.get("weekday_name")
        return f"El {when} es {weekday}." if weekday else f"Fecha: {when}."

    if tool == "finance.vat":
        base = _money(data["base_amount"], data["currency"])
        vat = _money(data["vat_amount"], data["currency"])
        total = _money(data["total_amount"], data["currency"])
        return f"IVA ({data['vat_rate']}%) de {base}: {vat}. Total: {total}."

    if tool == "validate.email_phone":
        parts: list[str] = []
        if data.get("email_valid") is not None:
            result = "válido" if data["email_valid"] else "no válido"
            parts.append(f"Email {result}")
        if data.get("phone_valid") is not None:
            result = "válido" if data["phone_valid"] else "no válido"
            parts.append(f"Teléfono {result}")
        return "; ".join(parts) + "." if parts else "No se pudo validar el dato."

    if tool == "units.convert":
        source_value = params.get("value", data["value"]) if params else data["value"]
        source_unit = params["from_unit"] if params and "from_unit" in params else data["from_unit"]
        source = _number(source_value)
        converted = _number(data["value"])
        return f"{source} {source_unit} = {converted} {data['to_unit']} ({data['dimension']})."

    if data:
        return " ".join(f"{key}: {value}" for key, value in data.items() if key != "currency")
    return ""


def format_response(
    response: GatewayResponse,
    *,
    tone: str = "short",
    language: str = "es",
) -> str:
    if response.envelope is None:
        return response.message or "No he podido procesar la petición."

    envelope = response.envelope
    raw_data: object = envelope.get("data")
    raw_metadata: object = envelope.get("metadata")
    data = (
        {str(key): value for key, value in cast("dict[object, Any]", raw_data).items()}
        if isinstance(raw_data, dict)
        else {}
    )
    metadata = cast("dict[str, Any]", raw_metadata) if isinstance(raw_metadata, dict) else {}
    text = _format_data(response.tool, data, response.params)

    warnings = [str(item) for item in cast("list[Any]", metadata.get("warnings", []))]
    if warnings:
        text += " Avisos: " + ", ".join(warnings) + "."

    if metadata.get("legal_disclaimer_required"):
        text += f" {_DISCLAIMER}"

    return text.strip()
