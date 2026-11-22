from decimal import Decimal

from app.context import ToolContext
from app.money import quantize_money
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.finance.factoring_simulation.schemas import (
    FactoringSimulationInput,
    FactoringSimulationOutput,
)


@tool(
    name="finance.factoring_simulation",
    version="0.1.0",
    title="Simular cesión de facturas",
    permissions=["finance.read"],
    data_classification="business",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Simula el anticipo, la reserva, el coste y el coste anualizado de una cesión "
        "de facturas con comisión sobre el importe total y cuota mensual opcional."
    ),
)
async def factoring_simulation(
    params: FactoringSimulationInput, ctx: ToolContext
) -> ToolResult[FactoringSimulationOutput]:
    amount = quantize_money(params.invoice_amount)
    advance_pct = quantize_money(params.advance_pct)
    fee_pct = quantize_money(params.fee_pct)
    monthly_fee = quantize_money(params.monthly_fee)
    months_billed = (params.term_days + 29) // 30

    advance_amount = quantize_money(amount * advance_pct / Decimal("100"))
    fee_amount = quantize_money(amount * fee_pct / Decimal("100"))
    monthly_fee_total = quantize_money(monthly_fee * months_billed)
    total_cost = quantize_money(fee_amount + monthly_fee_total)
    day0_proceeds = quantize_money(advance_amount - fee_amount)
    reserve_amount = quantize_money(amount - advance_amount)
    final_proceeds = quantize_money(amount - total_cost)
    cost_pct = quantize_money(total_cost / amount * Decimal("100"))
    effective_annual_cost_pct = quantize_money(
        cost_pct * Decimal("365") / Decimal(params.term_days)
    )

    warnings: list[str] = []
    if day0_proceeds < 0:
        warnings.append("fee_exceeds_advance")
    if effective_annual_cost_pct > Decimal("20"):
        warnings.append("high_effective_cost")
    if params.recourse:
        warnings.append("recourse_flagged")

    return tool_result(
        FactoringSimulationOutput(
            invoice_amount=amount,
            advance_pct=advance_pct,
            fee_pct=fee_pct,
            term_days=params.term_days,
            months_billed=months_billed,
            advance_amount=advance_amount,
            fee_amount=fee_amount,
            monthly_fee_total=monthly_fee_total,
            total_cost=total_cost,
            day0_proceeds=day0_proceeds,
            reserve_amount=reserve_amount,
            final_proceeds=final_proceeds,
            cost_pct=cost_pct,
            effective_annual_cost_pct=effective_annual_cost_pct,
            recourse=params.recourse,
            currency=params.currency,
        ),
        warnings=warnings,
        metadata_extra={
            "source": "user_input",
            "source_type": "user_input",
            "result_type": "calculation",
            "is_estimated": True,
            "confidence": 0.8,
            "currency": params.currency,
            "legal_disclaimer_required": True,
        },
    )
