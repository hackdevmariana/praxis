import asyncio
from typing import Any

from app import tools  # noqa: F401  # pyright: ignore[reportUnusedImport]
from app.context import ToolContext
from app.execution import execute_by_name
from app.registry import registry

CTX = ToolContext(request_id="sim-test", scopes=frozenset({"*"}))
GOLDEN = {
    "role_title": "Camarero/a",
    "headcount": 2,
    "gross_annual_salary": "22000",
    "recruitment_cost_per_hire": "800",
    "training_cost_per_hire": "300",
    "expected_annual_revenue_per_employee": "60000",
    "gross_margin_pct": "60",
    "severance_start_date": "2010-01-01",
    "severance_end_date": "2026-01-01",
}


def run(**kwargs: object) -> dict[str, Any]:
    payload = {**GOLDEN, **kwargs}
    return asyncio.run(execute_by_name("sim.hiring_decision", payload, CTX))


def test_registered_as_read_only_composite_tool() -> None:
    spec = registry.get("sim.hiring_decision")

    assert spec.read_only is True
    assert spec.idempotent is True
    assert spec.requires_confirmation is False
    assert set(spec.permissions) == {"sim.read", "legal.read"}


def test_golden_case_with_severance() -> None:
    envelope = run()
    data = envelope["data"]

    assert envelope["success"] is True
    assert data["simulator"] == "sim.hiring_decision"
    assert data["version"] == "0.1.0"
    assert [step["tool"] for step in data["steps"]] == [
        "sim.hiring_simulator",
        "legal.severance_calc",
    ]
    assert data["warnings"] == []
    assert data["total_annual_employer_cost"] == "57640.00"
    assert data["first_year_total_cost"] == "59840.00"
    assert data["net_annual_impact"] == "14360.00"
    assert data["payback_months"] == "3.68"
    assert data["severance_amount"] == "19300.88"
    assert envelope["metadata"]["source"] == "composite"
    assert envelope["metadata"]["step_count"] == 2


def test_severance_step_is_skipped_without_dates() -> None:
    envelope = run(severance_start_date=None, severance_end_date=None)
    data = envelope["data"]

    assert [step["step"] for step in data["steps"]] == ["costs"]
    assert data["severance_amount"] is None
    assert data["net_annual_impact"] == "14360.00"
    assert envelope["metadata"]["step_count"] == 1
