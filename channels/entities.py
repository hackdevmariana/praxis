import re
from decimal import Decimal
from typing import Any

from dateparser.search import search_dates

from channels.models import EntityRequirement
from channels.normalize import extract_decimal, extract_money, normalize_text

_URL_RE = re.compile(r"https?://[^\s\"\'<>]+", re.IGNORECASE)

_EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
_UNIT_RE = re.compile(
    r"(?P<value>\d+(?:[.,]\d+)?)\s*(?P<source>[a-zA-Zµ°/-]+)\s+"
    r"(?:a|en|to)\s+(?P<target>[a-zA-Zµ°/-]+)",
    re.IGNORECASE,
)
_UNIT_SYNONYMS = {
    "km": "km",
    "kilometro": "km",
    "kilometros": "km",
    "mi": "mi",
    "milla": "mi",
    "millas": "mi",
    "m": "m",
    "metro": "m",
    "metros": "m",
    "cm": "cm",
    "centimetro": "cm",
    "centimetros": "cm",
    "kg": "kg",
    "kilogramo": "kg",
    "kilogramos": "kg",
    "lb": "lb",
    "libra": "lb",
    "libras": "lb",
    "c": "c",
    "grados": "c",
    "f": "f",
    "km/h": "km/h",
    "mph": "mph",
}


def _extract_date(text: str) -> str | None:
    found = search_dates(
        text,
        languages=["es", "en"],
        settings={
            "TIMEZONE": "Europe/Madrid",
            "RETURN_AS_TIMEZONE_AWARE": True,
            "PREFER_DATES_FROM": "future",
        },
    )
    if not found:
        return None
    return found[0][1].date().isoformat()


def _canonical_unit(value: str) -> str:
    key = normalize_text(value).replace(" ", "")
    return _UNIT_SYNONYMS.get(key, key)


def _unit_match(text: str) -> re.Match[str] | None:
    return _UNIT_RE.search(normalize_text(text))


def _extract_contact(text: str) -> tuple[str, str] | None:
    email = _EMAIL_RE.search(text)
    if email is not None:
        return "email", email.group(0)
    phone = _PHONE_RE.search(text)
    if phone is None:
        return None
    digits = re.sub(r"\D", "", phone.group(0))
    if len(digits) < 9:
        return None
    return "phone", f"+{digits}" if digits.startswith("34") else digits


def extract_entities(
    requirements: tuple[EntityRequirement, ...],
    text: str,
) -> tuple[dict[str, Any], tuple[str, ...]]:
    params: dict[str, Any] = {}
    missing: list[str] = []

    for requirement in requirements:
        value: str | Decimal | None = None
        param = requirement.param

        if requirement.kind == "date":
            value = _extract_date(text)
        elif requirement.kind == "money":
            value = extract_money(text)
        elif requirement.kind == "decimal":
            unit = _unit_match(text)
            value = (
                extract_decimal(unit.group("value")) if unit is not None else extract_decimal(text)
            )
        elif requirement.kind == "unit":
            unit = _unit_match(text)
            if unit is not None:
                group = "source" if requirement.name == "from_unit" else "target"
                value = _canonical_unit(unit.group(group))
        elif requirement.kind == "contact":
            contact = _extract_contact(text)
            if contact is not None:
                param, value = contact
        elif requirement.kind == "url":
            m = _URL_RE.search(text)
            value = m.group(0).rstrip(".,);]") if m is not None else None
        elif requirement.kind == "text":
            # heuristic: use full message as query when no specific extractor applies
            stripped = text.strip()
            value = stripped if stripped else None

        if value is None:
            missing.append(requirement.prompt)
        else:
            params[param] = str(value)

    return params, tuple(missing)
