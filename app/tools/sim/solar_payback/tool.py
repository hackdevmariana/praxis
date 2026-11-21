from decimal import Decimal, localcontext

from app.context import ToolContext
from app.money import quantize_money
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.sim.solar_payback.schemas import CashflowYear, SolarPaybackInput, SolarPaybackOutput


@tool(
    name="sim.solar_payback",
    version="0.1.0",
    title="Simular amortización solar fotovoltaica",
    permissions=["sim.read"],
    data_classification="business",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Simula generación fotovoltaica, ahorro por autoconsumo y excedentes, payback, VPN y "
        "CO₂ evitado. No sustituye un estudio técnico ni la optimización fiscal."
    ),
)
async def solar_payback(
    params: SolarPaybackInput, ctx: ToolContext
) -> ToolResult[SolarPaybackOutput]:
    warnings: list[str] = []
    degradation = params.degradation_pct / Decimal("100")
    discount_rate = params.discount_rate_pct / Decimal("100")
    base_generation = params.pv_kwp * params.specific_yield_kwh_per_kwp

    cumulative = Decimal("0")
    npv = -params.capex
    payback: Decimal | None = None
    first_generation = Decimal("0")
    first_self_consumed = Decimal("0")
    first_exported = Decimal("0")
    first_savings = Decimal("0")
    cashflows: list[CashflowYear] = []

    with localcontext() as context:
        context.prec = 40
        for year in range(1, params.years + 1):
            generation = base_generation * (Decimal("1") - degradation) ** (year - 1)
            self_consumed = min(
                generation * params.self_consumption_ratio, params.annual_consumption_kwh
            )
            exported = generation - self_consumed
            savings = (
                self_consumed * params.electricity_price_eur_kwh
                + exported * params.export_price_eur_kwh
            )

            previous_cumulative = cumulative
            cumulative += savings
            npv += quantize_money(savings / (Decimal("1") + discount_rate) ** year)
            if payback is None and cumulative >= params.capex:
                payback = Decimal(year - 1) + (params.capex - previous_cumulative) / savings

            if year == 1:
                first_generation = generation
                first_self_consumed = self_consumed
                first_exported = exported
                first_savings = savings

            if params.include_cashflows:
                cashflows.append(
                    CashflowYear(
                        year=year,
                        generation_kwh=quantize_money(generation),
                        self_consumed_kwh=quantize_money(self_consumed),
                        exported_kwh=quantize_money(exported),
                        savings=quantize_money(savings),
                        cumulative=quantize_money(cumulative),
                    )
                )

    if payback is None:
        payback = Decimal(params.years)
        warnings.append("payback_not_reached")

    output = SolarPaybackOutput(
        annual_generation_kwh=quantize_money(first_generation),
        self_consumed_kwh=quantize_money(first_self_consumed),
        exported_kwh=quantize_money(first_exported),
        first_year_savings=quantize_money(first_savings),
        payback_years=quantize_money(payback),
        npv=quantize_money(npv),
        lifetime_savings=quantize_money(cumulative),
        co2_avoided_kg=quantize_money(first_self_consumed * Decimal("0.15")),
        cashflows=cashflows if params.include_cashflows else None,
        currency=params.currency,
    )

    return tool_result(
        output,
        warnings=warnings,
        metadata_extra={
            "source": "deterministic",
            "source_type": "deterministic",
            "result_type": "simulation",
            "is_estimated": True,
            "confidence": 0.85,
            "currency": params.currency,
            "legal_disclaimer_required": True,
        },
        summary=(
            f"Payback estimado en {output.payback_years} años; VPN {output.npv} {params.currency}."
        ),
    )
