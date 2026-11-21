from decimal import ROUND_HALF_UP, Decimal

from app.context import ToolContext
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.energy.omie.schemas import OmieInput, OmieOutput
from app.tools.energy.omie.series import ATTRIBUTION, SOURCE_URL, load_series

_PRICE_QUANTUM = Decimal("0.00001")


@tool(
    name="energy.omie",
    version="0.1.0",
    title="Precio mayorista OMIE",
    permissions=["energy.read"],
    data_classification="public",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    open_world=True,
    mcp_description=(
        "Precio marginal de la subasta diaria de OMIE para España o Portugal, en bloques "
        "de 15 minutos y EUR/kWh con 5 decimales."
    ),
)
async def omie_prices(
    params: OmieInput,
    ctx: ToolContext,
) -> ToolResult[OmieOutput]:
    series = await load_series(params.date, params.zone)
    periods = list(series.entry.value)
    cheapest = min(periods, key=lambda item: (item.price_eur_kwh, item.period))
    dearest = max(periods, key=lambda item: (item.price_eur_kwh, -item.period))
    average = (sum((item.price_eur_kwh for item in periods), Decimal(0)) / len(periods)).quantize(
        _PRICE_QUANTUM, rounding=ROUND_HALF_UP
    )

    warnings = list(series.warnings)
    if series.is_estimated:
        warnings.append("provisional_prices")

    return tool_result(
        OmieOutput(
            date=params.date,
            zone=params.zone,
            periods=periods,
            period_count=len(periods),
            min_price=cheapest.price_eur_kwh,
            min_period=cheapest.period,
            max_price=dearest.price_eur_kwh,
            max_period=dearest.period,
            avg_price=average,
        ),
        warnings=warnings,
        metadata_extra={
            "source": "omie",
            "source_type": "external_api",
            "source_url": SOURCE_URL,
            "retrieved_at": series.entry.retrieved_at,
            "valid_until": series.entry.valid_until,
            "result_type": "time_series",
            "is_estimated": series.is_estimated,
            "currency": "EUR",
            "unit": "EUR/kWh",
            "timezone": "Europe/Madrid",
            "attribution": ATTRIBUTION,
        },
    )
