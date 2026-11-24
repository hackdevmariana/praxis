from decimal import Decimal
from typing import Any

from app.context import ToolContext
from app.registry import tool
from app.result import ToolResult, tool_result
from app.sim.models import as_decimal, collect_warnings
from app.sim.pipeline import run_pipeline
from app.sim.pipelines import HIRING_DECISION
from app.tools.sim.hiring_decision.schemas import HiringDecisionInput, HiringDecisionOutput


def _optional_decimal(value: Any) -> Decimal | None:
    return None if value is None else as_decimal(value)


@tool(
    name="sim.hiring_decision",
    version="0.1.0",
    title="Simular decisión de contratación con riesgo de indemnización",
    permissions=["sim.read", "legal.read"],
    data_classification="business",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Compone sim.hiring_simulator y, si se aportan fechas, legal.severance_calc en un "
        "simulador versionado. Devuelve coste, retorno y exposición por indemnización con la "
        "traza de cada paso. No incluye convenios, bonificaciones ni asesoramiento laboral."
    ),
)
async def hiring_decision(
    params: HiringDecisionInput, ctx: ToolContext
) -> ToolResult[HiringDecisionOutput]:
    steps, outputs = await run_pipeline(HIRING_DECISION, params, ctx)
    costs = outputs["costs"]
    severance = outputs.get("severance")
    warnings = collect_warnings(steps)

    result = HiringDecisionOutput(
        simulator=HIRING_DECISION.name,
        version=HIRING_DECISION.version,
        steps=steps,
        warnings=warnings,
        total_annual_employer_cost=as_decimal(costs["total_annual_employer_cost"]),
        first_year_total_cost=as_decimal(costs["first_year_total_cost"]),
        net_annual_impact=_optional_decimal(costs["net_annual_impact"]),
        payback_months=_optional_decimal(costs["payback_months"]),
        severance_amount=as_decimal(severance["amount"]) if severance is not None else None,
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
            "pipeline": HIRING_DECISION.name,
            "pipeline_version": HIRING_DECISION.version,
            "step_count": len(steps),
        },
        summary=(
            f"Coste anual {result.total_annual_employer_cost} {params.currency} para "
            f"{params.headcount} persona(s); {len(steps)} paso(s) trazados."
        ),
    )
