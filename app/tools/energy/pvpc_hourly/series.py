import os
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, cast

from app.clock import today
from app.errors import ErrorCode, ToolError
from app.providers.cache import CacheEntry, TTLCache
from app.providers.http import get_json
from app.tools.energy.pvpc_hourly.schemas import Zone

ESIOS_URL = "https://api.esios.ree.es/archives/70/download_json"
SOURCE_URL = "https://api.esios.ree.es"
ATTRIBUTION = "ESIOS / Red Eléctrica de España"
_PRICE_QUANTUM = Decimal("0.00001")
_CACHE_TTL = timedelta(minutes=30)
_HISTORY_TTL = timedelta(days=1)
_STALE_TTL = timedelta(days=7)
_SERIES_SUFFIX: dict[Zone, str] = {
    Zone.peninsula: "PCB",
    Zone.canarias: "PCB",
    Zone.baleares: "PCB",
    Zone.ceuta: "CYM",
    Zone.melilla: "CYM",
}
_ZONE_TIMEZONE: dict[Zone, str] = {
    Zone.peninsula: "Europe/Madrid",
    Zone.canarias: "Atlantic/Canary",
    Zone.baleares: "Europe/Madrid",
    Zone.ceuta: "Europe/Madrid",
    Zone.melilla: "Europe/Madrid",
}


@dataclass(frozen=True, slots=True)
class HourValues:
    hour: int
    total: Decimal
    energy: Decimal


@dataclass(frozen=True, slots=True)
class SeriesResult:
    entry: CacheEntry[tuple[HourValues, ...]]
    warnings: tuple[str, ...]
    is_estimated: bool


_SERIES: TTLCache[tuple[HourValues, ...]] = TTLCache()
_LAST_GOOD: TTLCache[tuple[HourValues, ...]] = TTLCache()


def zone_timezone(zone: Zone) -> str:
    return _ZONE_TIMEZONE[zone]


def _key(day: date, zone: Zone) -> str:
    return f"{day.isoformat()}:{zone.value}"


def _is_tomorrow(day: date) -> bool:
    return day == today() + timedelta(days=1)


def _headers() -> dict[str, str]:
    token = os.environ.get("PRAXIS_ESIOS_API_KEY")
    return {"x-api-key": token} if token else {}


def _decimal(raw: Any) -> Decimal:
    if not isinstance(raw, str | int | Decimal):
        raise ToolError(ErrorCode.PROVIDER_UNAVAILABLE, "ESIOS devolvió un precio no válido.")
    try:
        return Decimal(str(raw).replace(",", "."))
    except InvalidOperation as error:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            "ESIOS devolvió un precio no válido.",
        ) from error


def _parse(payload: Any, day: date, zone: Zone) -> tuple[HourValues, ...]:
    if not isinstance(payload, dict):
        raise ToolError(ErrorCode.PROVIDER_UNAVAILABLE, "ESIOS devolvió una respuesta no válida.")
    block = cast("dict[str, Any]", payload)
    raw_rows = block.get("PVPC")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise ToolError("data_not_available", "ESIOS no publicó precios para la fecha solicitada.")
    rows = cast("list[Any]", raw_rows)

    suffix = _SERIES_SUFFIX[zone]
    values: list[HourValues] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ToolError(ErrorCode.PROVIDER_UNAVAILABLE, "ESIOS devolvió una fila no válida.")
        record = cast("dict[str, Any]", row)
        hour_raw = record.get("Hora")
        day_raw = record.get("Dia")
        if not isinstance(hour_raw, str) or not isinstance(day_raw, str):
            raise ToolError(ErrorCode.PROVIDER_UNAVAILABLE, "ESIOS devolvió una fila incompleta.")
        try:
            hour = int(hour_raw[:2])
            row_day = datetime.strptime(day_raw, "%d/%m/%Y").date()
        except ValueError as error:
            raise ToolError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                "ESIOS devolvió una fecha u hora no válida.",
            ) from error
        if hour < 0 or hour > 23 or row_day != day:
            raise ToolError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                "ESIOS devolvió datos de otro día o franja horaria.",
            )

        total_mwh = _decimal(record.get(suffix))
        teu_mwh = _decimal(record.get(f"TEU{suffix}"))
        values.append(
            HourValues(
                hour=hour,
                total=(total_mwh / 1000).quantize(_PRICE_QUANTUM, rounding=ROUND_HALF_UP),
                energy=((total_mwh - teu_mwh) / 1000).quantize(
                    _PRICE_QUANTUM, rounding=ROUND_HALF_UP
                ),
            )
        )

    values.sort(key=lambda value: value.hour)
    return tuple(values)


async def load_series(day: date, zone: Zone) -> SeriesResult:
    """Fetch (or reuse) the PVPC series for a day and zone."""
    if day > today() + timedelta(days=1):
        raise ToolError(
            ErrorCode.INVALID_PARAMS,
            "ESIOS solo publica el precio de hoy, mañana y días pasados.",
        )

    key = _key(day, zone)
    cached = _SERIES.get(key)
    is_estimated = _is_tomorrow(day)
    if cached is not None:
        return SeriesResult(entry=cached, warnings=(), is_estimated=is_estimated)

    try:
        payload = await get_json(
            ESIOS_URL,
            params={"locale": "es", "date": day.isoformat()},
            headers=_headers(),
        )
    except ToolError as error:
        stale = _LAST_GOOD.get(key)
        if stale is not None and error.code in {
            ErrorCode.PROVIDER_UNAVAILABLE,
            ErrorCode.RATE_LIMITED,
        }:
            return SeriesResult(
                entry=stale,
                warnings=("stale_data",),
                is_estimated=is_estimated,
            )
        raise

    series = _parse(payload, day, zone)
    ttl = _CACHE_TTL if day >= today() else _HISTORY_TTL
    entry = _SERIES.set(key, series, ttl)
    _LAST_GOOD.set(key, series, _STALE_TTL)
    return SeriesResult(entry=entry, warnings=(), is_estimated=is_estimated)
