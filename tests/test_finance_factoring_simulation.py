import asyncio
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.context import ToolContext
from app.result import ToolResult
from app.tools.finance.factoring_simulation.schemas import (
    FactoringSimulationInput,
    FactoringSimulationOutput,
)
from app.tools.finance.factoring_simulation.tool import factoring_simulation

CTX = ToolContext(request_id="test")

BASE = {
    "invoice_amount": "10000",
    "advance_pct": "80",
    "fee_pct": "2",
    "term_days": 60,
    "monthly_fee": "10",
}


def run_result(**kwargs: object) -> ToolResult[FactoringSimulationOutput]:
    return asyncio.run(factoring_simulation(FactoringSimulationInput.model_validate(kwargs), CTX))


def run(**kwargs: object) -> FactoringSimulationOutput:
    return run_result(**kwargs).data


def test_golden_case() -> None:
    result = run_result(**BASE)
    output = result.data

    assert result.warnings == []
    assert output.months_billed == 2
    assert output.advance_amount == Decimal("8000.00")
    assert output.fee_amount == Decimal("200.00")
    assert output.monthly_fee_total == Decimal("20.00")
    assert output.total_cost == Decimal("220.00")
    assert output.day0_proceeds == Decimal("7800.00")
    assert output.reserve_amount == Decimal("2000.00")
    assert output.final_proceeds == Decimal("9780.00")
    assert output.cost_pct == Decimal("2.20")
    assert output.effective_annual_cost_pct == Decimal("13.38")
    assert output.recourse is False


def test_single_month_without_monthly_fee() -> None:
    output = run(
        invoice_amount="1000",
        advance_pct="50",
        fee_pct="10",
        term_days=30,
    )

    assert output.months_billed == 1
    assert output.day0_proceeds == Decimal("400.00")
    assert output.reserve_amount == Decimal("500.00")
    assert output.final_proceeds == Decimal("900.00")
    assert output.cost_pct == Decimal("10.00")
    assert output.effective_annual_cost_pct == Decimal("121.67")


def test_high_effective_cost_warning() -> None:
    result = run_result(
        invoice_amount="10000",
        advance_pct="80",
        fee_pct="10",
        term_days=30,
    )

    assert result.warnings == ["high_effective_cost"]
    assert result.data.effective_annual_cost_pct == Decimal("121.67")


def test_recourse_warning() -> None:
    result = run_result(**{**BASE, "recourse": True})

    assert result.warnings == ["recourse_flagged"]


def test_fee_exceeds_advance_warning() -> None:
    result = run_result(
        invoice_amount="1000",
        advance_pct="10",
        fee_pct="20",
        term_days=30,
    )

    assert result.warnings == ["fee_exceeds_advance", "high_effective_cost"]
    assert result.data.day0_proceeds == Decimal("-100.00")


def test_metadata() -> None:
    result = run_result(**BASE)

    assert result.metadata_extra == {
        "source": "user_input",
        "source_type": "user_input",
        "result_type": "calculation",
        "is_estimated": True,
        "confidence": 0.8,
        "currency": "EUR",
        "legal_disclaimer_required": True,
    }


def test_invalid_inputs() -> None:
    with pytest.raises(ValidationError):
        FactoringSimulationInput.model_validate({**BASE, "invoice_amount": "0"})

    with pytest.raises(ValidationError):
        FactoringSimulationInput.model_validate({**BASE, "advance_pct": "0"})

    with pytest.raises(ValidationError):
        FactoringSimulationInput.model_validate({**BASE, "fee_pct": "101"})

    with pytest.raises(ValidationError):
        FactoringSimulationInput.model_validate({**BASE, "term_days": 0})
