from decimal import ROUND_HALF_UP, Decimal

from app.context import ToolContext
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.energy.pvpc_hourly.schemas import (
    Component,
    HourPrice,
    PvpcInput,
    PvpcOutput,
)
from app.tools.energy.pvpc_hourly.series import (
    ATTRIBUTION,
    SOURCE_URL,
    load_series,
    zone_timezone,
)

_PRICE_QUANTUM = Decimal("0.00001")


@tool(
    name="energy.pvpc_hourly",
    version="0.1.0",
    title="Precio horario PVPC",
    permissions=["energy.read"],
    data_classification="public",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    open_world=True,
    mcp_description=(
        "Precio horario del PVPC de ESIOS para un día y zona (península, Canarias, Baleares, "
        "Ceuta o Melilla). Devuelve el total o solo la energía en EUR/kWh con 5 decimales."
    ),
)
async def pvpc_hourly(
    params: PvpcInput,
    ctx: ToolContext,
) -> ToolResult[PvpcOutput]:
    series = await load_series(params.date, params.zone)
    hours = [
        HourPrice(
            hour=item.hour,
            price_eur_kwh=item.total if params.component is Component.total else item.energy,
        )
        for item in series.entry.value
    ]
    cheapest = min(hours, key=lambda item: (item.price_eur_kwh, item.hour))
    dearest = max(hours, key=lambda item: (item.price_eur_kwh, -item.hour))
    average = (sum((item.price_eur_kwh for item in hours), Decimal(0)) / len(hours)).quantize(
        _PRICE_QUANTUM, rounding=ROUND_HALF_UP
    )

    warnings = list(series.warnings)
    if series.is_estimated:
        warnings.append("provisional_prices")

    return tool_result(
        PvpcOutput(
            date=params.date,
            zone=params.zone,
            component=params.component,
            hours=hours,
            min_price=cheapest.price_eur_kwh,
            min_hour=cheapest.hour,
            max_price=dearest.price_eur_kwh,
            max_hour=dearest.hour,
            avg_price=average,
        ),
        warnings=warnings,
        metadata_extra={
            "source": "esios",
            "source_type": "external_api",
            "source_url": SOURCE_URL,
            "retrieved_at": series.entry.retrieved_at,
            "valid_until": series.entry.valid_until,
            "result_type": "time_series",
            "is_estimated": series.is_estimated,
            "currency": "EUR",
            "unit": "EUR/kWh",
            "timezone": zone_timezone(params.zone),
            "attribution": ATTRIBUTION,
        },
    )
