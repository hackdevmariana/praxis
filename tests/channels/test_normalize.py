from decimal import Decimal

from channels.normalize import extract_decimal, extract_money, normalize_text


def test_normalize_text_removes_accents_and_punctuation() -> None:
    assert normalize_text("¿Cuánto es el IVA de 1.500 €?") == "cuanto es el iva de 1.500 eur"


def test_normalize_text_applies_synonyms() -> None:
    assert normalize_text("valida este email") == "valida este correo"


def test_extract_decimal_supports_spanish_format() -> None:
    assert extract_decimal("1.500,50 €") == Decimal("1500.50")
    assert extract_decimal("1250,50") == Decimal("1250.50")
    assert extract_decimal("1500.50") == Decimal("1500.50")


def test_extract_money_ignores_vat_rate() -> None:
    assert extract_money("súmale el 21% a 300") == Decimal("300")
    assert extract_money("¿cuánto es el IVA de 1500?") == Decimal("1500")
