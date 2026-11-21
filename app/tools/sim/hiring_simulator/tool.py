from decimal import Decimal

from app.context import ToolContext
from app.money import quantize_money
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.sim.hiring_simulator.schemas import HiringSimulatorInput, HiringSimulatorOutput


@tool(
    name="sim.hiring_simulator",
    version="0.1.0",
    title="Simular coste y retorno de contratación",
    permissions=["sim.read"],
    data_classification="business",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Estima el coste anual y de primer año de contratar personal, con retorno, payback y "
        "rampa de productividad opcionales. No incluye bonificaciones ni convenios."
    ),
)
async def hiring_simulator(
    params: HiringSimulatorInput, ctx: ToolContext
) -> ToolResult[HiringSimulatorOutput]:
    rate = params.employer_contribution_rate_pct / Decimal("100")
    employer_cost_per_employee = quantize_money(params.gross_annual_salary * (Decimal("1") + rate))
    total_annual_employer_cost = quantize_money(
        employer_cost_per_employee * Decimal(params.headcount)
    )
    monthly_cost_per_employee = quantize_money(employer_cost_per_employee / Decimal("12"))
    monthly_total_cost = quantize_money(total_annual_employer_cost / Decimal("12"))
    one_off_costs = quantize_money(
        (params.recruitment_cost_per_hire + params.training_cost_per_hire)
        * Decimal(params.headcount)
    )
    first_year_total_cost = quantize_money(total_annual_employer_cost + one_off_costs)

    annual_revenue_total = None
    annual_gross_profit_total = None
    net_annual_impact = None
    payback_months = None
    if (
        params.expected_annual_revenue_per_employee is not None
        and params.gross_margin_pct is not None
    ):
        ramp_factor = Decimal(12 - params.ramp_up_months) / Decimal("12")
        annual_revenue_total = quantize_money(
            params.expected_annual_revenue_per_employee * Decimal(params.headcount) * ramp_factor
        )
        margin = params.gross_margin_pct / Decimal("100")
        annual_gross_profit_total = quantize_money(annual_revenue_total * margin)
        net_annual_impact = quantize_money(annual_gross_profit_total - total_annual_employer_cost)
        if net_annual_impact > 0:
            payback_months = quantize_money(
                one_off_costs / ((net_annual_impact / Decimal(params.headcount)) / Decimal("12"))
            )

    output = HiringSimulatorOutput(
        employer_cost_per_employee=employer_cost_per_employee,
        total_annual_employer_cost=total_annual_employer_cost,
        monthly_cost_per_employee=monthly_cost_per_employee,
        monthly_total_cost=monthly_total_cost,
        one_off_costs=one_off_costs,
        first_year_total_cost=first_year_total_cost,
        annual_revenue_total=annual_revenue_total,
        annual_gross_profit_total=annual_gross_profit_total,
        net_annual_impact=net_annual_impact,
        payback_months=payback_months,
        currency=params.currency,
    )

    return tool_result(
        output,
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
            f"Coste anual {total_annual_employer_cost} {params.currency} para "
            f"{params.headcount} persona(s)."
        ),
    )
