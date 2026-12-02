"""BDNS provider mapping, caching, and local filtering."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, cast

from app.clock import MADRID, now, today
from app.errors import ErrorCode, ToolError
from app.providers.cache import CacheEntry, TTLCache
from app.providers.http import get_json
from app.tools.grants.search_bdns.schemas import GrantItem, GrantSort, SearchBdnsInput

BDNS_URL = "https://infosubvenciones.es/bdnstrans/api/convocatorias/busqueda"
SOURCE_URL = "https://infosubvenciones.es/bdnstrans/"
ATTRIBUTION = "Sistema Nacional de Publicidad de Subvenciones y Ayudas Públicas (BDNS)"
DATASET_VERSION = "snpsap-1.1.0"
_CACHE_TTL = timedelta(hours=12)
_MAX_FETCH_PAGES = 3


@dataclass(frozen=True, slots=True)
class RawGrant:
    grant_id: str
    title: str
    organ: str
    deadline: date | None
    amount_min: Decimal | None
    amount_max: Decimal | None
    url: str
    cnae_codes: tuple[str, ...]
    province: str | None


@dataclass(frozen=True, slots=True)
class SearchPage:
    items: tuple[RawGrant, ...]
    total_elements: int
    last: bool


_CACHE: TTLCache[SearchPage] = TTLCache()


def clear_cache() -> None:
    _CACHE.clear()


def _as_str(value: Any) -> str | None:
    if isinstance(value, str):
        text = value.strip()
        return text or None
    if isinstance(value, int | float):
        return str(value)
    return None


def _as_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, str):
        text = value.strip().replace(".", "").replace(",", ".")
        if not text:
            return None
        try:
            return Decimal(text)
        except InvalidOperation:
            return None
    return None


def _parse_date(raw: Any) -> date | None:
    text = _as_str(raw)
    if text is None:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return None


def _extract_cnae_codes(record: dict[str, Any]) -> tuple[str, ...]:
    codes: list[str] = []
    for key in ("sectores", "sectoresCnae", "codigosCnae"):
        raw = record.get(key)
        if not isinstance(raw, list):
            continue
        for item in cast("list[Any]", raw):
            if isinstance(item, dict):
                item_rec = cast("dict[str, Any]", item)
                code = _as_str(item_rec.get("codigo") or item_rec.get("code") or item_rec.get("id"))
            else:
                code = _as_str(item)
            if code and code.isdigit():
                codes.append(code)
    # dedupe preserving order
    seen: set[str] = set()
    out: list[str] = []
    for code in codes:
        if code not in seen:
            seen.add(code)
            out.append(code)
    return tuple(out)


def _extract_province(record: dict[str, Any]) -> str | None:
    for key in ("provincia", "region", "ambitoGeografico"):
        value = _as_str(record.get(key))
        if value:
            return value
    regiones = record.get("regiones")
    if isinstance(regiones, list) and regiones:
        first = cast(Any, regiones[0])
        if isinstance(first, dict):
            return _as_str(cast("dict[str, Any]", first).get("descripcion"))
    return None


def _extract_organ(record: dict[str, Any]) -> str:
    for key in ("organoConvocante", "organo", "nivel3", "administracion"):
        value = _as_str(record.get(key))
        if value:
            return value
    return "Organismo no disponible"


def _extract_grant_id(record: dict[str, Any]) -> str | None:
    for key in ("codigoBDNS", "numeroConvocatoria", "id"):
        value = _as_str(record.get(key))
        if value:
            return value
    return None


def _extract_url(record: dict[str, Any], grant_id: str) -> str:
    for key in ("url", "sedeElectronica", "enlace"):
        value = _as_str(record.get(key))
        if value and value.startswith("http"):
            return value
    return f"https://www.infosubvenciones.es/bdnstrans/GE/es/convocatoria/{grant_id}"


def _extract_amounts(record: dict[str, Any]) -> tuple[Decimal | None, Decimal | None]:
    amount_max = _as_decimal(
        record.get("importeTotal") or record.get("presupuestoTotal") or record.get("cuantiaTotal")
    )
    amount_min = _as_decimal(record.get("importeMinimo") or record.get("cuantiaMinima"))
    return amount_min, amount_max


def _parse_record(record: dict[str, Any]) -> RawGrant | None:
    grant_id = _extract_grant_id(record)
    title = _as_str(record.get("descripcion") or record.get("titulo") or record.get("title"))
    if grant_id is None or title is None:
        return None
    deadline = _parse_date(
        record.get("fechaRecepcion") or record.get("fechaFinSolicitud") or record.get("deadline")
    )
    amount_min, amount_max = _extract_amounts(record)
    return RawGrant(
        grant_id=grant_id,
        title=title,
        organ=_extract_organ(record),
        deadline=deadline,
        amount_min=amount_min,
        amount_max=amount_max,
        url=_extract_url(record, grant_id),
        cnae_codes=_extract_cnae_codes(record),
        province=_extract_province(record),
    )


def _parse_page(payload: Any) -> SearchPage:
    if not isinstance(payload, dict):
        raise ToolError(ErrorCode.PROVIDER_UNAVAILABLE, "BDNS devolvió una respuesta no válida.")
    block = cast("dict[str, Any]", payload)
    raw_content = block.get("content")
    if not isinstance(raw_content, list):
        raise ToolError(ErrorCode.PROVIDER_UNAVAILABLE, "BDNS devolvió una respuesta no válida.")
    items: list[RawGrant] = []
    for raw in cast("list[Any]", raw_content):
        if isinstance(raw, dict):
            parsed = _parse_record(cast("dict[str, Any]", raw))
            if parsed is not None:
                items.append(parsed)
    total = block.get("totalElements")
    last = block.get("last")
    return SearchPage(
        items=tuple(items),
        total_elements=int(total) if isinstance(total, int) else len(items),
        last=bool(last) if isinstance(last, bool) else True,
    )


def _api_params(params: SearchBdnsInput, api_page: int) -> dict[str, Any]:
    api: dict[str, Any] = {"page": api_page, "pageSize": params.page_size}
    if params.query:
        api["descripcion"] = params.query
    if params.deadline_after:
        api["fechaDesde"] = params.deadline_after.strftime("%d/%m/%Y")
    if params.sort is GrantSort.deadline:
        api["order"] = "fechaRecepcion"
        api["direccion"] = "asc"
    return api


async def _fetch_page(params: SearchBdnsInput, api_page: int) -> CacheEntry[SearchPage]:
    cache_key = f"{api_page}:{params.model_dump_json(exclude_none=True)}"
    cached = _CACHE.get(cache_key)
    if cached is not None:
        return cached
    payload = await get_json(BDNS_URL, params=_api_params(params, api_page))
    page = _parse_page(payload)
    return _CACHE.set(cache_key, page, _CACHE_TTL)


def _needs_local_filters(params: SearchBdnsInput) -> bool:
    return any(
        value is not None
        for value in (params.cnae, params.province, params.min_amount, params.max_amount)
    )


def _matches_cnae(item: RawGrant, cnae: str | None) -> bool | None:
    if cnae is None:
        return True
    if not item.cnae_codes:
        return None
    return any(code.startswith(cnae) or cnae.startswith(code) for code in item.cnae_codes)


def _matches_province(item: RawGrant, province: str | None) -> bool | None:
    if province is None:
        return True
    if item.province is None:
        return None
    return province.casefold() in item.province.casefold()


def _matches_amount(item: RawGrant, params: SearchBdnsInput) -> bool | None:
    if params.min_amount is None and params.max_amount is None:
        return True
    if item.amount_min is None and item.amount_max is None:
        return None
    item_min = item.amount_min if item.amount_min is not None else Decimal(0)
    item_max = item.amount_max if item.amount_max is not None else Decimal("Infinity")
    if params.min_amount is not None and item_max < params.min_amount:
        return False
    return not (params.max_amount is not None and item_min > params.max_amount)


def _status(deadline: date | None) -> tuple[str, bool]:
    if deadline is None:
        return "open", True
    return ("open" if deadline >= today(MADRID) else "closed"), False


def _to_item(item: RawGrant) -> tuple[GrantItem, bool]:
    status, missing_deadline = _status(item.deadline)
    return (
        GrantItem(
            grant_id=item.grant_id,
            title=item.title,
            organ=item.organ,
            deadline=item.deadline,
            amount_min=item.amount_min,
            amount_max=item.amount_max,
            status=cast("Any", status),
            url=item.url,
        ),
        missing_deadline,
    )


def _sort_items(items: list[GrantItem], sort: GrantSort) -> list[GrantItem]:
    if sort is GrantSort.deadline:
        return sorted(
            items,
            key=lambda i: (i.deadline is None, i.deadline or date.max, i.grant_id),
        )
    if sort is GrantSort.amount_desc:
        return sorted(
            items,
            key=lambda i: (
                i.amount_max is None,
                -(i.amount_max or Decimal(0)),
                i.grant_id,
            ),
        )
    if sort is GrantSort.amount_asc:
        return sorted(
            items,
            key=lambda i: (
                i.amount_max is None,
                i.amount_max or Decimal(0),
                i.grant_id,
            ),
        )
    return items


async def search_bdns(params: SearchBdnsInput) -> tuple[list[GrantItem], int, datetime, list[str]]:
    warnings: list[str] = []
    missing_deadline_count = 0
    missing_field_excluded = 0

    if (
        params.min_amount is not None
        and params.max_amount is not None
        and params.min_amount > params.max_amount
    ):
        raise ToolError(ErrorCode.INVALID_PARAMS, "min_amount no puede ser mayor que max_amount.")

    if _needs_local_filters(params):
        matched: list[GrantItem] = []
        seen: set[str] = set()
        api_page = 0
        last = False
        total_elements = 0
        retrieved_at = now()
        while api_page < _MAX_FETCH_PAGES:
            entry = await _fetch_page(params, api_page)
            page = entry.value
            retrieved_at = entry.retrieved_at
            total_elements = page.total_elements
            last = page.last
            for raw in page.items:
                if raw.grant_id in seen:
                    continue
                seen.add(raw.grant_id)
                cnae_ok = _matches_cnae(raw, params.cnae)
                prov_ok = _matches_province(raw, params.province)
                amt_ok = _matches_amount(raw, params)
                if cnae_ok is None or prov_ok is None or amt_ok is None:
                    missing_field_excluded += 1
                    continue
                if not (cnae_ok and prov_ok and amt_ok):
                    continue
                item, missing_deadline = _to_item(raw)
                if missing_deadline:
                    missing_deadline_count += 1
                matched.append(item)
            api_page += 1
            if last:
                break
        if not last:
            warnings.append("partial_results")
        sorted_items = _sort_items(matched, params.sort)
        total = len(sorted_items) if last else total_elements
        start = (params.page - 1) * params.page_size
        end = start + params.page_size
        page_items = sorted_items[start:end]
    else:
        entry = await _fetch_page(params, params.page - 1)
        page = entry.value
        retrieved_at = entry.retrieved_at
        total = page.total_elements
        seen: set[str] = set()
        items: list[GrantItem] = []
        for raw in page.items:
            if raw.grant_id in seen:
                continue
            seen.add(raw.grant_id)
            item, missing_deadline = _to_item(raw)
            if missing_deadline:
                missing_deadline_count += 1
            items.append(item)
        page_items = _sort_items(items, params.sort)

    if missing_deadline_count:
        warnings.append("no_deadline")
    if missing_field_excluded:
        warnings.append("items_missing_fields")

    return page_items, total, retrieved_at, warnings
