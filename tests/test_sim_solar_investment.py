import asyncio
from typing import Any

import pytest

from app import tools  # noqa: F401  # pyright: ignore[reportUnusedImport]
from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.execution import execute_by_name
from app.registry import registry

CTX = ToolContext(request_id="sim-test", scopes=frozenset({"*"}))
GOLDEN = {
    "annual_consumption_kwh": "8000",
    "pv_kwp": "10",
    "capex": "12000",
    "electricity_price_eur_kwh": "0.25",
    "export_price_eur_kwh": "0.08",
    "degradation_pct": "0.5",
    "years": 25,
    "discount_rate_pct": "3",
}


def run(**kwargs: object) -> dict[str, Any]:
    payload = {**GOLDEN, **kwargs}
    return asyncio.run(execute_by_name("sim.solar_investment", payload, CTX))


def test_registered_as_read_only_composite_tool() -> None:
    spec = registry.get("sim.solar_investment")

    assert spec.read_only is True
    assert spec.idempotent is True
    assert spec.requires_confirmation is False
    assert set(spec.permissions) == {"sim.read", "energy.read"}


def test_golden_case_traces_both_steps() -> None:
    envelope = run()
    data = envelope["data"]

    assert envelope["success"] is True
    assert data["simulator"] == "sim.solar_investment"
    assert data["version"] == "0.1.0"
    assert [step["tool"] for step in data["steps"]] == [
        "sim.solar_payback",
        "energy.carbon_footprint",
    ]
    assert data["steps"][0]["source"] == "deterministic"
    assert data["steps"][0]["result_type"] == "simulation"
    assert data["steps"][1]["result_type"] == "calculation"
    assert data["steps"][1]["tool_version"] == "0.1.0"
    assert data["steps"][0]["retrieved_at"] is not None
    assert data["warnings"] == []
    assert data["payback_years"] == "4.86"
    assert data["npv"] == "29801.35"
    assert data["first_year_savings"] == "2480.00"
    assert data["self_consumed_kwh"] == "8000.00"
    assert data["avoided_kgco2e"] == "1200.00"
    assert envelope["metadata"]["source"] == "composite"
    assert envelope["metadata"]["step_count"] == 2


def test_custom_carbon_factor_keeps_provider_warning() -> None:
    envelope = run(carbon_factor_kg_per_kwh="0.2")

    assert envelope["data"]["avoided_kgco2e"] == "1600.00"
    assert envelope["data"]["warnings"] == ["custom_factors"]
    assert envelope["data"]["steps"][1]["warnings"] == ["custom_factors"]
    assert envelope["metadata"]["warnings"] == ["custom_factors"]


def test_step_failure_identifies_pipeline_and_step() -> None:
    restricted = ToolContext(
        request_id="sim-test",
        scopes=frozenset({"*"}),
        allowed_tools=frozenset({"sim.solar_investment"}),
    )

    with pytest.raises(ToolError) as raised:
        asyncio.run(execute_by_name("sim.solar_investment", GOLDEN, restricted))

    assert raised.value.code == ErrorCode.TOOL_NOT_AVAILABLE
    assert raised.value.details["pipeline"] == "sim.solar_investment"
    assert raised.value.details["step"] == "payback"
