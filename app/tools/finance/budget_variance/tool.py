from decimal import Decimal

from app.context import ToolContext
from app.money import quantize_money
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.finance.budget_variance.schemas import (
    BudgetLineOutput,
    BudgetVarianceInput,
    BudgetVarianceOutput,
)


def _pct(numerator: Decimal, denominator: Decimal) -> Decimal | None:
    if denominator == 0:
        return None
    return quantize_money(numerator / denominator * 100)


@tool(
    name="finance.budget_variance",
    version="0.1.0",
    title="Comparar presupuesto con real",
    permissions=["finance.read"],
    data_classification="business",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Compara importes planificados y reales por línea, desviación absoluta y porcentual, "
        "y totales con recuento de líneas sobre, bajo y en presupuesto."
    ),
)
async def budget_variance(
    params: BudgetVarianceInput, ctx: ToolContext
) -> ToolResult[BudgetVarianceOutput]:
    lines: list[BudgetLineOutput] = []
    planned_total = Decimal("0")
    actual_total = Decimal("0")
    undefined = False

    for index, line in enumerate(params.lines, start=1):
        planned = quantize_money(line.planned)
        actual = quantize_money(line.actual)
        variance = quantize_money(actual - planned)
        variance_pct = _pct(variance, planned)
        direction = "over" if variance > 0 else "under" if variance < 0 else "on_track"
        if variance_pct is None:
            undefined = True
        lines.append(
            BudgetLineOutput(
                index=index,
                department=line.department,
                category=line.category,
                item=line.item,
                planned=planned,
                actual=actual,
                variance=variance,
                variance_pct=variance_pct,
                direction=direction,
            )
        )
        planned_total = quantize_money(planned_total + planned)
        actual_total = quantize_money(actual_total + actual)

    variance_total = quantize_money(actual_total - planned_total)
    variance_total_pct = _pct(variance_total, planned_total)
    if variance_total_pct is None:
        undefined = True

    return tool_result(
        BudgetVarianceOutput(
            lines=lines,
            planned_total=planned_total,
            actual_total=actual_total,
            variance_total=variance_total,
            variance_total_pct=variance_total_pct,
            count_over_budget=sum(line.direction == "over" for line in lines),
            count_under_budget=sum(line.direction == "under" for line in lines),
            count_on_track=sum(line.direction == "on_track" for line in lines),
            currency=params.currency,
        ),
        warnings=["undefined_ratio"] if undefined else [],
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
