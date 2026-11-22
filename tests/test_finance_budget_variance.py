import asyncio
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.context import ToolContext
from app.result import ToolResult
from app.tools.finance.budget_variance.schemas import (
    BudgetVarianceInput,
    BudgetVarianceOutput,
)
from app.tools.finance.budget_variance.tool import budget_variance

CTX = ToolContext(request_id="test")

BASE = {
    "lines": [
        {"category": "Gastos", "item": "Alquiler", "planned": "1000", "actual": "1200"},
        {"category": "Gastos", "item": "Nóminas", "planned": "5000", "actual": "4800"},
        {"category": "Gastos", "item": "Marketing", "planned": "500", "actual": "0"},
    ]
}


def run_result(**kwargs: object) -> ToolResult[BudgetVarianceOutput]:
    return asyncio.run(budget_variance(BudgetVarianceInput.model_validate(kwargs), CTX))


def run(**kwargs: object) -> BudgetVarianceOutput:
    return run_result(**kwargs).data


def test_golden_case() -> None:
    result = run_result(**BASE)
    output = result.data

    assert result.warnings == []
    assert output.planned_total == Decimal("6500.00")
    assert output.actual_total == Decimal("6000.00")
    assert output.variance_total == Decimal("-500.00")
    assert output.variance_total_pct == Decimal("-7.69")
    assert output.count_over_budget == 1
    assert output.count_under_budget == 2
    assert output.count_on_track == 0
    assert output.currency == "EUR"
    assert [line.variance for line in output.lines] == [
        Decimal("200.00"),
        Decimal("-200.00"),
        Decimal("-500.00"),
    ]
    assert [line.variance_pct for line in output.lines] == [
        Decimal("20.00"),
        Decimal("-4.00"),
        Decimal("-100.00"),
    ]
    assert [line.direction for line in output.lines] == ["over", "under", "under"]


def test_zero_planned_warns_once() -> None:
    result = run_result(lines=[{"item": "Extra", "planned": "0", "actual": "50"}])

    assert result.warnings == ["undefined_ratio"]
    assert result.data.lines[0].variance == Decimal("50.00")
    assert result.data.lines[0].variance_pct is None
    assert result.data.lines[0].direction == "over"
    assert result.data.variance_total_pct is None


def test_all_on_track() -> None:
    output = run(lines=[{"item": "A", "planned": "100", "actual": "100"}])

    assert output.variance_total == Decimal("0.00")
    assert output.variance_total_pct == Decimal("0.00")
    assert output.count_on_track == 1
    assert output.count_over_budget == 0
    assert output.count_under_budget == 0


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
        BudgetVarianceInput.model_validate({"lines": []})

    with pytest.raises(ValidationError):
        BudgetVarianceInput.model_validate(
            {"lines": [{"item": "A", "planned": "-1", "actual": "10"}]}
        )

    with pytest.raises(ValidationError):
        BudgetVarianceInput.model_validate({"lines": [{"planned": "100", "actual": "100"}]})
