from channels.entities import extract_entities
from channels.loader import load_intents
from channels.models import EntityRequirement


def _requirements(intent_key: str) -> tuple[EntityRequirement, ...]:
    intent = next(item for item in load_intents() if item.key == intent_key)
    return intent.requires


def test_extract_spanish_relative_date() -> None:
    params, missing = extract_entities(_requirements("datetime.weekday"), "qué día es mañana")
    assert missing == ()
    assert "date" in params


def test_extract_money_param() -> None:
    params, missing = extract_entities(_requirements("finance.vat_add"), "súmale el 21% a 300")
    assert missing == ()
    assert params == {"amount": "300"}


def test_extract_contact_param() -> None:
    params, missing = extract_entities(
        _requirements("validation.email_phone"),
        "valida este email juan@example.com",
    )
    assert missing == ()
    assert params == {"email": "juan@example.com"}


def test_extract_phone_param() -> None:
    params, missing = extract_entities(
        _requirements("validation.email_phone"),
        "verifica el teléfono 612 345 678",
    )
    assert missing == ()
    assert params == {"phone": "612345678"}


def test_extract_unit_params() -> None:
    params, missing = extract_entities(_requirements("units.convert"), "convierte 5 km a millas")
    assert missing == ()
    assert params == {"value": "5", "from_unit": "km", "to_unit": "mi"}


def test_missing_entity_is_reported() -> None:
    params, missing = extract_entities(_requirements("finance.vat_add"), "¿cuánto es el IVA?")
    assert params == {}
    assert missing == ("Indica el importe",)
