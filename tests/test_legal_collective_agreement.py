import asyncio
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.context import ToolContext
from app.result import ToolResult
from app.tools.legal.collective_agreement.schemas import (
    CollectiveAgreementInput,
    CollectiveAgreementOutput,
)
from app.tools.legal.collective_agreement.tool import collective_agreement

CTX = ToolContext(request_id="test")


def run_result(**kwargs: object) -> ToolResult[CollectiveAgreementOutput]:
    params = CollectiveAgreementInput.model_validate(kwargs)
    return asyncio.run(collective_agreement(params, CTX))


def run(**kwargs: object) -> CollectiveAgreementOutput:
    return run_result(**kwargs).data


def test_golden_exact_madrid() -> None:
    result = run_result(
        cnae="5610",
        province="Madrid",
        year=2026,
        activity_description="Restaurante de cocina mediterránea",
    )
    output = result.data

    assert output.agreement_name == "Convenio Colectivo de Hostelería de la Comunidad de Madrid"
    assert output.code == "28001245011999"
    assert output.scope == "Hostelería"
    assert output.cnae == "5610"
    assert output.province == "Madrid"
    assert output.year == 2026
    assert output.minimum_annual_salary == Decimal("18000.00")
    assert output.annual_working_hours == 1800
    assert output.vacation_days == 30
    assert output.valid_from == date(2026, 1, 1)
    assert output.valid_to == date(2026, 12, 31)
    assert output.confidence == Decimal("0.95")
    assert output.alternatives == []
    assert output.needs_review is False
    assert result.warnings == []
    assert result.metadata_extra["source"] == "regcon"
    assert result.metadata_extra["dataset_version"] == "2026.1"
    assert result.metadata_extra["valid_until"] == date(2026, 12, 13)
    assert result.metadata_extra["confidence"] == 0.95
    assert result.metadata_extra["is_estimated"] is False
    assert result.metadata_extra["legal_disclaimer_required"] is True


def test_exact_with_dotted_cnae() -> None:
    output = run(cnae="56.10", province="Madrid", year=2026)

    assert output.cnae == "5610"
    assert output.code == "28001245011999"
    assert output.confidence == Decimal("0.95")
    assert output.needs_review is False


def test_golden_no_match() -> None:
    result = run_result(cnae="9999", province="Madrid", year=2026)
    output = result.data

    assert output.agreement_name is None
    assert output.code is None
    assert output.minimum_annual_salary is None
    assert output.annual_working_hours is None
    assert output.vacation_days is None
    assert output.valid_from is None
    assert output.valid_to is None
    assert output.confidence == Decimal("0.00")
    assert output.needs_review is True
    assert result.warnings == ["no_match"]
    assert "revisión manual" in (result.summary or "")


def test_prefix_fallback() -> None:
    result = run_result(cnae="5611", province="Madrid", year=2026)

    assert result.data.code == "28001245011999"
    assert result.data.confidence == Decimal("0.70")
    assert result.warnings == ["cnae_prefix_match"]


def test_province_fallback_with_wildcard_cnae() -> None:
    result = run_result(cnae="5610", province="Valencia", year=2026)

    assert result.data.code == "28009999001234"
    assert result.data.confidence == Decimal("0.55")
    assert result.warnings == ["province_match"]


def test_multiple_matches_require_review_without_description() -> None:
    output = run(cnae="5621", province="Madrid", year=2026)

    assert output.code == "28001245012001"
    assert output.confidence == Decimal("0.70")
    assert output.needs_review is True
    assert len(output.alternatives) == 1
    assert output.alternatives[0].code == "28001245012002"
    assert output.alternatives[0].confidence == Decimal("0.70")


def test_activity_description_disambiguates() -> None:
    output = run(
        cnae="5621",
        province="Madrid",
        year=2026,
        activity_description="catering para comedor",
    )

    assert output.code == "28001245012001"
    assert output.needs_review is False
    assert len(output.alternatives) == 1


def test_outdated_agreement_uses_last_published_table() -> None:
    result = run_result(cnae="5630", province="Madrid", year=2030)

    assert result.data.code == "28001245011998"
    assert result.data.minimum_annual_salary == Decimal("17000.00")
    assert result.data.valid_to == date(2024, 12, 31)
    assert result.data.confidence == Decimal("0.70")
    assert result.warnings == ["outdated_agreement"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"cnae": "ABC", "province": "Madrid", "year": 2026},
        {"cnae": "5610", "province": "Madrid", "year": 2031},
    ],
)
def test_invalid_input(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        CollectiveAgreementInput.model_validate(kwargs)
