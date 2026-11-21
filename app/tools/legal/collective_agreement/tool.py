from datetime import timedelta

from app.context import ToolContext
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.legal.collective_agreement.dataset import (
    find_agreement,
    load_dataset,
    normalize_cnae,
)
from app.tools.legal.collective_agreement.schemas import (
    CollectiveAgreementInput,
    CollectiveAgreementOutput,
)


@tool(
    name="legal.collective_agreement",
    version="0.1.0",
    title="Determinar convenio colectivo aplicable",
    permissions=["legal.read"],
    data_classification="business",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Determina el convenio colectivo aplicable por CNAE, provincia y año a partir de un "
        "snapshot versionado de REGCON, con alternatives y revisión manual si no es concluyente."
    ),
)
async def collective_agreement(
    params: CollectiveAgreementInput, ctx: ToolContext
) -> ToolResult[CollectiveAgreementOutput]:
    dataset = load_dataset()
    cnae = normalize_cnae(params.cnae)
    match = find_agreement(dataset, cnae, params.province, params.year, params.activity_description)
    agreement = match.agreement

    output = CollectiveAgreementOutput(
        agreement_name=agreement.agreement_name if agreement else None,
        code=agreement.code if agreement else None,
        scope=agreement.scope if agreement else None,
        cnae=cnae,
        province=params.province,
        year=params.year,
        minimum_annual_salary=match.table.minimum_annual_salary if match.table else None,
        annual_working_hours=match.table.annual_working_hours if match.table else None,
        vacation_days=match.table.vacation_days if match.table else None,
        valid_from=agreement.valid_from if agreement else None,
        valid_to=agreement.valid_to if agreement else None,
        confidence=match.confidence,
        alternatives=list(match.alternatives),
        needs_review=match.needs_review,
    )

    return tool_result(
        output,
        warnings=list(match.warnings),
        metadata_extra={
            "source": "regcon",
            "source_type": "dataset",
            "valid_until": dataset.snapshot_date + timedelta(days=30),
            "result_type": "lookup",
            "is_estimated": False,
            "confidence": float(match.confidence),
            "dataset_version": dataset.dataset_version,
            "legal_disclaimer_required": True,
        },
        summary=(
            f"Convenio {agreement.agreement_name} (confianza {match.confidence})."
            if agreement
            else "Sin convenio coincidente; requiere revisión manual."
        ),
    )
