import asyncio
from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.context import ToolContext
from app.errors import ToolError
from app.result import ToolResult
from app.tools.legal.company_risk.schemas import CompanyRiskInput, CompanyRiskOutput
from app.tools.legal.company_risk.tool import company_risk

CTX = ToolContext(request_id="test")
GOLDEN = {"company_name": "Construcciones Ejemplo S.L.", "cif": "B12345674"}


def run_result(**kwargs: object) -> ToolResult[CompanyRiskOutput]:
    params = CompanyRiskInput.model_validate({**GOLDEN, **kwargs})
    return asyncio.run(company_risk(params, CTX))


def run(**kwargs: object) -> CompanyRiskOutput:
    return run_result(**kwargs).data


def test_golden_high_risk() -> None:
    result = run_result()
    output = result.data

    assert output.company_name == "Construcciones Ejemplo S.L."
    assert output.cif == "B12345674"
    assert output.risk_level == "high"
    assert output.score == 70
    assert output.sources_checked == ["borme", "registro_concursal"]
    assert [signal.model_dump() for signal in output.signals] == [
        {
            "source": "registro_concursal",
            "type": "concurso_activo",
            "date": date(2026, 9, 1),
            "description": "Concurso de acreedores activo",
            "severity": "high",
            "url": "https://www.publicidadconcursal.es/consulta-publica",
        },
        {
            "source": "borme",
            "type": "reduccion_capital",
            "date": date(2026, 5, 10),
            "description": "Reducción de capital social",
            "severity": "medium",
            "url": "https://www.boe.es/diario_borme/",
        },
    ]
    assert output.checked_at.tzinfo is not None
    assert result.warnings == []
    assert result.metadata_extra["source"] == "borme+registro_concursal"
    assert result.metadata_extra["source_type"] == "dataset"
    assert result.metadata_extra["result_type"] == "analysis"
    assert result.metadata_extra["datasets_version"] == "2026.1"
    assert result.metadata_extra["is_estimated"] is True
    assert result.metadata_extra["confidence"] == 0.85
    assert result.metadata_extra["legal_disclaimer_required"] is True
    assert result.metadata_extra["valid_until"] - output.checked_at == timedelta(hours=24)


def test_golden_no_signals() -> None:
    output = run(company_name="Empresa Sana S.L.", cif="B87654323")

    assert output.risk_level == "low"
    assert output.score == 0
    assert output.signals == []
    assert output.sources_checked == ["borme", "registro_concursal"]


@pytest.mark.parametrize("cif", ["B00000000", "B12345670"])
def test_invalid_cif(cif: str) -> None:
    with pytest.raises(ToolError) as excinfo:
        run(cif=cif)

    assert excinfo.value.code == "invalid_tax_id"
    assert excinfo.value.details["cif"] == cif


def test_disabled_source_filters_signals() -> None:
    result = run_result(include_concursal=False)

    assert result.data.score == 10
    assert result.data.risk_level == "low"
    assert result.data.sources_checked == ["borme"]
    assert [signal.type for signal in result.data.signals] == ["reduccion_capital"]


def test_delinquency_unavailable_warning() -> None:
    result = run_result(include_delinquency=True)

    assert result.warnings == ["delinquency_unavailable"]
    assert "registro_concursal" in result.data.sources_checked


def test_no_sources_available() -> None:
    result = run_result(include_borme=False, include_concursal=False)

    assert result.data.risk_level == "unknown"
    assert result.data.score is None
    assert result.data.signals == []
    assert result.data.sources_checked == []
    assert result.warnings == ["no_sources_available"]
    assert result.metadata_extra["source"] == "none"


def test_no_match() -> None:
    result = run_result(company_name="Empresa Inexistente S.L.", cif="B33333337")

    assert result.data.risk_level == "unknown"
    assert result.data.score is None
    assert result.data.signals == []
    assert result.data.sources_checked == ["borme", "registro_concursal"]
    assert result.warnings == ["no_match"]


def test_name_matching_without_cif() -> None:
    output = run(company_name="  construcciones ejemplo S.L. ", cif=None)

    assert output.cif is None
    assert output.risk_level == "high"
    assert output.score == 70


def test_signals_sorted_by_severity_then_date() -> None:
    output = run(company_name="Inversiones Delta S.L.", cif="B11111119")
    assert [signal.severity for signal in output.signals] == ["high", "medium"]

    output = run(company_name="Logística Omega S.L.", cif="B44444446")
    assert [signal.date for signal in output.signals] == [date(2026, 7, 20), date(2026, 1, 15)]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"company_name": "X"},
        {"company_name": "Empresa", "cif": "x" * 21},
    ],
)
def test_invalid_input(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        CompanyRiskInput.model_validate(kwargs)
