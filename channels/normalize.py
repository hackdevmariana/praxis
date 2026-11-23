import re
from decimal import Decimal, InvalidOperation

from unidecode import unidecode

_SYNONYM_GROUPS: dict[str, tuple[str, ...]] = {
    "iva": ("impuesto", "vat"),
    "correo": ("email",),
    "telefono": ("telefono", "numero"),
    "convertir": ("convierte", "pasa"),
}


def normalize_text(text: str) -> str:
    value = unidecode(text).lower().strip()
    value = re.sub(r"[¿?¡!]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    for canonical, synonyms in _SYNONYM_GROUPS.items():
        for synonym in synonyms:
            value = re.sub(rf"\b{re.escape(synonym)}\b", canonical, value)
    return value


def extract_decimal(text: str) -> Decimal | None:
    match = re.search(
        r"(?<![\w])(?:\d{1,3}(?:[.\s]\d{3})+|\d+)(?:[.,]\d{1,2})?(?![\w])",
        text,
    )
    if match is None:
        return None

    value = match.group(0).replace(" ", "")
    if "," in value and "." in value:
        if value.rfind(",") > value.rfind("."):
            value = value.replace(".", "").replace(",", ".")
        else:
            value = value.replace(",", "")
    elif "," in value:
        value = value.replace(",", "." if re.search(r",\d{1,2}$", value) else "")

    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def extract_money(text: str) -> Decimal | None:
    normalized = normalize_text(text)
    prefix = re.search(r"(?:iva de|iva a|anade iva a)\s+(.+)$", normalized)
    if prefix is not None:
        return extract_decimal(prefix.group(1))
    if re.search(r"\d+%\s+a\s+", normalized):
        suffix = normalized.split(" a ", 1)[1]
        return extract_decimal(suffix)
    return extract_decimal(text)
