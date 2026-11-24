from app.context import ToolContext
from app.registry import tool
from app.result import ToolResult, tool_result
from app.sim.models import as_decimal, collect_warnings
from app.sim.pipeline import run_pipeline
from app.sim.pipelines import SOLAR_INVESTMENT
from app.tools.sim.solar_investment.schemas import SolarInvestmentInput, SolarInvestmentOutput


@tool(
    name="sim.solar_investment",
    version="0.1.0",
    title="Simular inversión fotovoltaica con impacto de carbono",
    permissions=["sim.read", "energy.read"],
    data_classification="business",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Compone sim.solar_payback y energy.carbon_footprint en un único simulador versionado. "
        "Devuelve payback, VPN, ahorro y CO2 evitado, con la traza y las fuentes de cada paso. "
        "No sustituye un estudio técnico ni un inventario de emisiones auditado."
    ),
)
async def solar_investment(
    params: SolarInvestmentInput, ctx: ToolContext
) -> ToolResult[SolarInvestmentOutput]:
    steps, outputs = await run_pipeline(SOLAR_INVESTMENT, params, ctx)
    payback = outputs["payback"]
    carbon = outputs["carbon"]
    warnings = collect_warnings(steps)

    result = SolarInvestmentOutput(
        simulator=SOLAR_INVESTMENT.name,
        version=SOLAR_INVESTMENT.version,
        steps=steps,
        warnings=warnings,
        payback_years=as_decimal(payback["payback_years"]),
        npv=as_decimal(payback["npv"]),
        first_year_savings=as_decimal(payback["first_year_savings"]),
        annual_generation_kwh=as_decimal(payback["annual_generation_kwh"]),
        self_consumed_kwh=as_decimal(payback["self_consumed_kwh"]),
        exported_kwh=as_decimal(payback["exported_kwh"]),
        avoided_kgco2e=as_decimal(carbon["total_kgco2e"]),
        currency=params.currency,
    )

    return tool_result(
        result,
        warnings=warnings,
        metadata_extra={
            "source": "composite",
            "source_type": "composite",
            "result_type": "simulation",
            "is_estimated": True,
            "confidence": 0.8,
            "currency": params.currency,
            "legal_disclaimer_required": True,
            "pipeline": SOLAR_INVESTMENT.name,
            "pipeline_version": SOLAR_INVESTMENT.version,
            "step_count": len(steps),
        },
        summary=(
            f"Payback {result.payback_years} años; VPN {result.npv} {params.currency}; "
            f"CO2 evitado {result.avoided_kgco2e} kg."
        ),
    )
