from datetime import timedelta

from app.clock import now
from app.context import ToolContext
from app.errors import ToolError
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.legal.company_risk.dataset import find_company, load_dataset
from app.tools.legal.company_risk.schemas import (
    CompanyRiskInput,
    CompanyRiskOutput,
    RiskSignal,
)
from app.tools.validate.spanish_id.schemas import SpanishIdInput
from app.tools.validate.spanish_id.tool import spanish_id

WEIGHTS = {
    "concurso_activo": 60,
    "disolucion_liquidacion": 40,
    "morosidad": 40,
    "reduccion_capital": 10,
    "cambio_administrador": 5,
}
SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}


def _sort_key(signal: RiskSignal) -> tuple[int, int, int]:
    return (
        SEVERITY_RANK.get(signal.severity, 3),
        0 if signal.date else 1,
        -signal.date.toordinal() if signal.date else 0,
    )


@tool(
    name="legal.company_risk",
    version="0.1.0",
    title="Evaluar riesgo público de empresa",
    permissions=["legal.read"],
    data_classification="business",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Evalúa señales públicas de riesgo de una empresa desde BORME y Registro Concursal. "
        "Es una heurística orientativa, no un scoring crediticio ni asesoramiento legal."
    ),
)
async def company_risk(params: CompanyRiskInput, ctx: ToolContext) -> ToolResult[CompanyRiskOutput]:
    warnings: list[str] = []
    checked_at = now()
    cif = None
    if params.cif:
        validation = await spanish_id(SpanishIdInput(value=params.cif), ctx)
        normalized = validation.data.normalized
        if not validation.data.valid or (len(normalized) == 9 and normalized[1:8] == "0000000"):
            raise ToolError(
                "invalid_tax_id",
                "El CIF de la empresa no es válido.",
                details={"cif": normalized},
            )
        cif = normalized

    sources: list[str] = []
    if params.include_borme:
        sources.append("borme")
    if params.include_concursal:
        sources.append("registro_concursal")
    if params.include_delinquency:
        warnings.append("delinquency_unavailable")
    if not sources:
        warnings.append("no_sources_available")

    dataset = load_dataset()
    company = find_company(dataset, cif, params.company_name)
    signals: list[RiskSignal] = []
    score = None
    risk_level = "unknown"

    if company is None:
        warnings.append("no_match")
    elif sources:
        signals = sorted(
            (
                RiskSignal(**entry.model_dump())
                for entry in company.signals
                if entry.source in sources
            ),
            key=_sort_key,
        )
        score = min(100, sum(WEIGHTS.get(signal.type, 5) for signal in signals))
        risk_level = "high" if score >= 60 else "medium" if score >= 30 else "low"

    output = CompanyRiskOutput(
        company_name=params.company_name,
        cif=cif,
        risk_level=risk_level,
        score=score,
        signals=signals,
        sources_checked=sources,
        checked_at=checked_at,
    )

    return tool_result(
        output,
        warnings=warnings,
        metadata_extra={
            "source": "+".join(sources) if sources else "none",
            "source_type": "dataset",
            "valid_until": checked_at + timedelta(hours=24),
            "result_type": "analysis",
            "is_estimated": True,
            "confidence": 0.85,
            "datasets_version": dataset.dataset_version,
            "legal_disclaimer_required": True,
        },
        summary=(
            f"Riesgo {risk_level} para {params.company_name} "
            f"(score {score if score is not None else 'n/d'})."
        ),
    )
