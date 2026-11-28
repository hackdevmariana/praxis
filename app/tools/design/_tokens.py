from __future__ import annotations

import hashlib
import re
import secrets
from typing import Any, cast

from app.providers.design import DesignFilters, DesignTemplate, DesignTemplateRepository

SECTION_KINDS = {
    "navbar",
    "hero",
    "logo_strip",
    "features",
    "how_it_works",
    "pricing",
    "testimonials",
    "stats",
    "team",
    "gallery",
    "faq",
    "cta",
    "contact",
    "sidebar",
    "breadcrumbs",
    "footer",
}

MOODS = {
    "modern",
    "minimal",
    "brutalist",
    "editorial",
    "corporate",
    "playful",
    "luxury",
    "retro",
    "technical",
}

HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def resolve_seed(seed: str | None, brand_key: str | None = None) -> str:
    if seed and seed.strip():
        return seed.strip()
    if brand_key and brand_key.strip():
        return brand_key.strip()
    return secrets.token_urlsafe(8)


def stable_index(seed: str, total: int) -> int:
    if total <= 0:
        return 0
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    return int(digest, 16) % total


def _hex_to_rgb(value: str) -> tuple[int, int, int] | None:
    v = value.strip()
    if not HEX_RE.match(v):
        return None
    h = v.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _linearize(channel: int) -> float:
    c = channel / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def contrast_ratio(fg: str, bg: str) -> float | None:
    a = _hex_to_rgb(fg)
    b = _hex_to_rgb(bg)
    if a is None or b is None:
        return None
    la = 0.2126 * _linearize(a[0]) + 0.7152 * _linearize(a[1]) + 0.0722 * _linearize(a[2])
    lb = 0.2126 * _linearize(b[0]) + 0.7152 * _linearize(b[1]) + 0.0722 * _linearize(b[2])
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def passes_contrast(template: DesignTemplate, level: str) -> bool:
    if level == "none":
        return True
    ratio = contrast_ratio(
        str(template.palette.get("text", "")), str(template.palette.get("background", ""))
    )
    if ratio is None:
        return True
    threshold = 7.0 if level == "aaa" else 4.5
    return ratio >= threshold


def normalize_structure(structure: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    sections_obj = structure.get("sections", [])
    extra_obj = structure.get("raw_sections", [])
    sections_raw: list[Any] = (
        list(cast(list[Any], sections_obj)) if isinstance(sections_obj, list) else []
    )
    extra_raw: list[Any] = list(cast(list[Any], extra_obj)) if isinstance(extra_obj, list) else []
    normalized: list[dict[str, Any]] = []
    raw_sections: list[str] = []
    seen: set[str] = set()
    for x in extra_raw:
        if isinstance(x, str) and x not in raw_sections:
            raw_sections.append(x)
    for item in sections_raw:
        payload: dict[str, Any]
        if isinstance(item, str):
            kind = item.strip().lower()
            payload = {"kind": kind, "purpose": "", "elements": []}
        elif isinstance(item, dict):
            item_dict = cast(dict[str, Any], item)
            kind_obj = (
                item_dict.get("kind") or item_dict.get("type") or item_dict.get("section") or ""
            )
            kind = str(kind_obj).strip().lower()
            elements_obj = item_dict.get("elements", [])
            elements_list: list[Any] = (
                list(cast(list[Any], elements_obj)) if isinstance(elements_obj, list) else []
            )
            purpose_obj = item_dict.get("purpose") or item_dict.get("description") or ""
            payload = {
                "kind": kind,
                "purpose": str(purpose_obj),
                "elements": [str(e) for e in elements_list if isinstance(e, (str, int, float))],
            }
        else:
            continue
        if kind in SECTION_KINDS:
            if kind not in seen:
                seen.add(kind)
                normalized.append(payload)
        elif kind and kind not in raw_sections:
            raw_sections.append(kind)
    return normalized, raw_sections


async def pick_template(
    repo: DesignTemplateRepository,
    *,
    seed: str,
    filters: DesignFilters,
    contrast: str = "aa",
) -> DesignTemplate | None:
    exclude = set(filters.exclude_ids)
    for _ in range(20):
        current_filters = DesignFilters(
            mood=filters.mood,
            page_type=filters.page_type,
            mode=filters.mode,
            exclude_ids=tuple(exclude),
        )
        tpl = await repo.pick(seed=seed, filters=current_filters)
        if tpl is None:
            return None
        if passes_contrast(tpl, contrast):
            return tpl
        exclude.add(tpl.id)
    return None
