from datetime import date
from decimal import ROUND_HALF_UP, Decimal, localcontext

from app.context import ToolContext
from app.money import quantize_money
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.legal.severance_calc.schemas import (
    DismissalType,
    SeveranceBreakdown,
    SeveranceInput,
    SeveranceOutput,
)

CUTOFF = date(2012, 2, 12)
TWO_DECIMALS = Decimal("0.01")
LEGAL_REFERENCES = {
    DismissalType.objective: "Art. 53.1.b ET (20 días/año, máx. 12 mensualidades)",
    DismissalType.improper: (
        "DT 11ª ET (45 días/año antes de 12/02/2012 y 33 después, máx. 720 días)"
    ),
    DismissalType.temporary: "Art. 49.1.c ET (12 días/año)",
}


def _two_decimals(value: Decimal) -> Decimal:
    return value.quantize(TWO_DECIMALS, rounding=ROUND_HALF_UP)


@tool(
    name="legal.severance_calc",
    version="0.1.0",
    title="Calcular indemnización por despido",
    permissions=["legal.read"],
    data_classification="business",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Calcula una indemnización orientativa por extinción de contrato según el tipo "
        "de despido, con doble tramo para antigüedad anterior al 12/02/2012 y topes legales."
    ),
)
async def calculate_severance(
    params: SeveranceInput, ctx: ToolContext
) -> ToolResult[SeveranceOutput]:
    with localcontext() as context:
        context.prec = 40
        days_of_service = (params.end_date - params.start_date).days
        years = Decimal(days_of_service) / Decimal("365")
        breakdown = SeveranceBreakdown(
            pre_2012_days=None,
            post_2012_days=None,
            pre_2012_period_days=None,
            post_2012_period_days=None,
        )
        cap: int | None = None

        if params.dismissal_type is DismissalType.temporary:
            indemnity_full = years * Decimal("12")
        elif params.dismissal_type is DismissalType.objective:
            indemnity_full = years * Decimal("20")
            cap = 360
        elif params.start_date < CUTOFF:
            pre_period = max(0, min((CUTOFF - params.start_date).days, days_of_service))
            post_period = max(0, (params.end_date - CUTOFF).days)
            pre_days = Decimal(pre_period) / Decimal("365") * Decimal("45")
            post_days = Decimal(post_period) / Decimal("365") * Decimal("33")
            indemnity_full = pre_days + post_days
            cap = 720 if pre_days <= Decimal("720") else 1260
            breakdown = SeveranceBreakdown(
                pre_2012_days=_two_decimals(pre_days),
                post_2012_days=_two_decimals(post_days),
                pre_2012_period_days=pre_period,
                post_2012_period_days=post_period,
            )
        else:
            indemnity_full = years * Decimal("33")
            cap = 720

        cap_applied = False
        indemnity_effective = indemnity_full
        if cap is not None and indemnity_full > Decimal(cap):
            cap_applied = True
            indemnity_effective = Decimal(cap)
        amount = quantize_money(params.gross_annual_salary / Decimal("365") * indemnity_effective)

    output = SeveranceOutput(
        days_of_service=days_of_service,
        years_of_service=_two_decimals(years),
        indemnity_days=_two_decimals(indemnity_effective),
        amount=amount,
        cap_applied=cap_applied,
        breakdown=breakdown,
        legal_reference=LEGAL_REFERENCES[params.dismissal_type],
        currency=params.currency,
    )
    return tool_result(
        output,
        metadata_extra={
            "source": "deterministic",
            "source_type": "deterministic",
            "result_type": "calculation",
            "is_estimated": False,
            "currency": params.currency,
            "legal_disclaimer_required": True,
        },
        summary=f"Indemnización orientativa de {amount} {params.currency}.",
    )
