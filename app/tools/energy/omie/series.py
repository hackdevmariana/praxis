from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from app.clock import today
from app.errors import ErrorCode, ToolError
from app.providers.cache import CacheEntry, TTLCache
from app.providers.http import get_text_or_none
from app.tools.energy.omie.schemas import MarketZone, PeriodPrice

OMIE_URL = "https://www.omie.es/en/file-download"
SOURCE_URL = "https://www.omie.es"
ATTRIBUTION = "OMIE — Operador del Mercado Ibérico de Energía"
_PRICE_QUANTUM = Decimal("0.00001")
_CACHE_TTL = timedelta(minutes=30)
_HISTORY_TTL = timedelta(days=1)
_STALE_TTL = timedelta(days=7)

Series = tuple[PeriodPrice, ...]


@dataclass(frozen=True, slots=True)
class SeriesResult:
    entry: CacheEntry[Series]
    warnings: tuple[str, ...]
    is_estimated: bool


_SERIES: TTLCache[Series] = TTLCache()
_LAST_GOOD: TTLCache[Series] = TTLCache()


def _key(day: date, zone: MarketZone) -> str:
    return f"{day.isoformat()}:{zone.value}"


def _decimal(raw: str) -> Decimal:
    try:
        return Decimal(raw.strip().replace(",", "."))
    except InvalidOperation as error:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            "OMIE devolvió un precio no válido.",
        ) from error


def _parse(payload: str, day: date, zone: MarketZone) -> Series:
    lines = [line.strip() for line in payload.splitlines() if line.strip()]
    if not lines or "MARGINALPDBC" not in lines[0]:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            "OMIE devolvió un fichero de precios no válido.",
        )

    column = 5 if zone is MarketZone.es else 4
    periods: list[PeriodPrice] = []
    for line in lines[1:]:
        if line == "*":
            break
        fields: list[str] = line.split(";")
        if len(fields) < 6:
            raise ToolError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                "OMIE devolvió una fila incompleta.",
            )
        try:
            row_day = date(int(fields[0]), int(fields[1]), int(fields[2]))
            period = int(fields[3])
        except ValueError as error:
            raise ToolError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                "OMIE devolvió una fila no válida.",
            ) from error
        if row_day != day or period < 1:
            raise ToolError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                "OMIE devolvió datos de otro día o periodo.",
            )
        offset = (period - 1) * 15
        periods.append(
            PeriodPrice(
                period=period,
                start_time=f"{offset // 60:02d}:{offset % 60:02d}",
                price_eur_kwh=(_decimal(fields[column]) / 1000).quantize(
                    _PRICE_QUANTUM, rounding=ROUND_HALF_UP
                ),
            )
        )

    if not periods:
        raise ToolError("data_not_available", "OMIE no publicó precios para la fecha solicitada.")
    return tuple(periods)


async def load_series(day: date, zone: MarketZone) -> SeriesResult:
    """Fetch (or reuse) the OMIE marginal prices for a day and market."""
    if day > today() + timedelta(days=1):
        raise ToolError(
            ErrorCode.INVALID_PARAMS,
            "OMIE solo publica el precio de hoy, mañana y días pasados.",
        )

    key = _key(day, zone)
    cached = _SERIES.get(key)
    is_estimated = day == today() + timedelta(days=1)
    if cached is not None:
        return SeriesResult(entry=cached, warnings=(), is_estimated=is_estimated)

    try:
        payload = await get_text_or_none(
            OMIE_URL,
            params={
                "parents": "marginalpdbc",
                "filename": f"marginalpdbc_{day.strftime('%Y%m%d')}.1",
            },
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

    if payload is None:
        raise ToolError("data_not_available", "OMIE no publicó fichero para la fecha solicitada.")

    series = _parse(payload, day, zone)
    ttl = _CACHE_TTL if day >= today() else _HISTORY_TTL
    entry = _SERIES.set(key, series, ttl)
    _LAST_GOOD.set(key, series, _STALE_TTL)
    return SeriesResult(entry=entry, warnings=(), is_estimated=is_estimated)
