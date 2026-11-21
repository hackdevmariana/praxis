from decimal import ROUND_HALF_UP, Decimal

from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.money import quantize_money
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.energy.cheapest_hours.schemas import (
    CheapestHoursInput,
    CheapestHoursOutput,
    SelectedHour,
)
from app.tools.energy.pvpc_hourly.schemas import Component, HourPrice, Zone
from app.tools.energy.pvpc_hourly.series import (
    ATTRIBUTION,
    SOURCE_URL,
    load_series,
    zone_timezone,
)

_PRICE_QUANTUM = Decimal("0.00001")


def _selected(prices: list[HourPrice], hours_needed: int, contiguous: bool) -> list[HourPrice]:
    if contiguous:
        start = min(
            range(len(prices) - hours_needed + 1),
            key=lambda index: (
                sum(item.price_eur_kwh for item in prices[index : index + hours_needed]),
                index,
            ),
        )
        return prices[start : start + hours_needed]
    cheapest = sorted(prices, key=lambda item: (item.price_eur_kwh, item.hour))[:hours_needed]
    return sorted(cheapest, key=lambda item: item.hour)


@tool(
    name="energy.cheapest_hours",
    version="0.1.0",
    title="Horas más baratas",
    permissions=["energy.read"],
    data_classification="public",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    open_world=True,
    mcp_description=(
        "Selecciona las horas más baratas del PVPC de un día, en ventana contigua o "
        "individualmente, y estima el coste de repartir un consumo entre ellas."
    ),
)
async def cheapest_hours(
    params: CheapestHoursInput,
    ctx: ToolContext,
) -> ToolResult[CheapestHoursOutput]:
    try:
        zone = Zone(params.zone)
        component = Component(params.component)
    except ValueError as error:
        raise ToolError(ErrorCode.INVALID_PARAMS, "Zona o componente desconocido.") from error

    series = await load_series(params.date, zone)
    prices = [
        HourPrice(
            hour=item.hour,
            price_eur_kwh=item.total if component is Component.total else item.energy,
        )
        for item in series.entry.value
    ]
    selected = _selected(prices, params.hours_needed, params.contiguous)
    average = (sum((item.price_eur_kwh for item in selected), Decimal(0)) / len(selected)).quantize(
        _PRICE_QUANTUM, rounding=ROUND_HALF_UP
    )
    cost = (
        quantize_money(params.consumption_kwh * average)
        if params.consumption_kwh is not None
        else None
    )

    warnings = list(series.warnings)
    if series.is_estimated:
        warnings.append("provisional_prices")

    return tool_result(
        CheapestHoursOutput(
            date=params.date,
            hours_needed=params.hours_needed,
            contiguous=params.contiguous,
            start_hour=selected[0].hour,
            end_hour=selected[-1].hour + 1,
            selected_hours=[
                SelectedHour(hour=item.hour, price_eur_kwh=item.price_eur_kwh) for item in selected
            ],
            avg_price=average,
            max_price=max(item.price_eur_kwh for item in selected),
            estimated_cost=cost,
        ),
        warnings=warnings,
        metadata_extra={
            "source": "esios",
            "source_type": "external_api",
            "source_url": SOURCE_URL,
            "retrieved_at": series.entry.retrieved_at,
            "valid_until": series.entry.valid_until,
            "result_type": "calculation",
            "is_estimated": series.is_estimated,
            "currency": "EUR",
            "unit": "EUR/kWh",
            "timezone": zone_timezone(zone),
            "attribution": ATTRIBUTION,
        },
    )
