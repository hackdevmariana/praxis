import asyncio
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.context import ToolContext
from app.result import ToolResult
from app.tools.sim.hiring_simulator.schemas import HiringSimulatorInput, HiringSimulatorOutput
from app.tools.sim.hiring_simulator.tool import hiring_simulator

CTX = ToolContext(request_id="test")
BASE = {
    "role_title": "Camarero/a",
    "headcount": 2,
    "gross_annual_salary": "22000",
    "employer_contribution_rate_pct": "31",
}


def run_result(**kwargs: object) -> ToolResult[HiringSimulatorOutput]:
    params = HiringSimulatorInput.model_validate({**BASE, **kwargs})
    return asyncio.run(hiring_simulator(params, CTX))


def run(**kwargs: object) -> HiringSimulatorOutput:
    return run_result(**kwargs).data


def test_golden_with_return() -> None:
    result = run_result(
        recruitment_cost_per_hire="800",
        training_cost_per_hire="300",
        expected_annual_revenue_per_employee="60000",
        gross_margin_pct="60",
        ramp_up_months=0,
    )

    assert result.data.model_dump() == {
        "employer_cost_per_employee": Decimal("28820.00"),
        "total_annual_employer_cost": Decimal("57640.00"),
        "monthly_cost_per_employee": Decimal("2401.67"),
        "monthly_total_cost": Decimal("4803.33"),
        "one_off_costs": Decimal("2200.00"),
        "first_year_total_cost": Decimal("59840.00"),
        "annual_revenue_total": Decimal("120000.00"),
        "annual_gross_profit_total": Decimal("72000.00"),
        "net_annual_impact": Decimal("14360.00"),
        "payback_months": Decimal("3.68"),
        "currency": "EUR",
    }
    assert result.metadata_extra["source"] == "deterministic"
    assert result.metadata_extra["result_type"] == "simulation"
    assert result.metadata_extra["is_estimated"] is True
    assert result.metadata_extra["currency"] == "EUR"


def test_golden_without_return() -> None:
    output = run()

    assert output.employer_cost_per_employee == Decimal("28820.00")
    assert output.total_annual_employer_cost == Decimal("57640.00")
    assert output.one_off_costs == Decimal("0.00")
    assert output.first_year_total_cost == Decimal("57640.00")
    assert output.annual_revenue_total is None
    assert output.annual_gross_profit_total is None
    assert output.net_annual_impact is None
    assert output.payback_months is None


def test_ramp_up_reduces_revenue_only() -> None:
    output = run(
        headcount=1,
        ramp_up_months=3,
        expected_annual_revenue_per_employee="60000",
        gross_margin_pct="60",
    )

    assert output.total_annual_employer_cost == Decimal("28820.00")
    assert output.annual_revenue_total == Decimal("45000.00")
    assert output.annual_gross_profit_total == Decimal("27000.00")
    assert output.net_annual_impact == Decimal("-1820.00")
    assert output.payback_months is None


def test_single_headcount() -> None:
    output = run(headcount=1)

    assert output.employer_cost_per_employee == Decimal("28820.00")
    assert output.total_annual_employer_cost == Decimal("28820.00")
    assert output.monthly_total_cost == Decimal("2401.67")


def test_no_profitability_returns_null_payback() -> None:
    output = run(
        headcount=1,
        expected_annual_revenue_per_employee="10000",
        gross_margin_pct="50",
    )

    assert output.net_annual_impact == Decimal("-23820.00")
    assert output.payback_months is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"expected_annual_revenue_per_employee": "60000"},
        {"gross_margin_pct": "60"},
        {"gross_margin_pct": "120", "expected_annual_revenue_per_employee": "60000"},
        {"headcount": 0},
    ],
)
def test_invalid_input(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        HiringSimulatorInput.model_validate({**BASE, **kwargs})
