import asyncio
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.context import ToolContext
from app.result import ToolResult
from app.tools.sim.solar_payback.schemas import SolarPaybackInput, SolarPaybackOutput
from app.tools.sim.solar_payback.tool import solar_payback

CTX = ToolContext(request_id="test")
GOLDEN = {
    "annual_consumption_kwh": "8000",
    "pv_kwp": "10",
    "self_consumption_ratio": "0.6",
    "specific_yield_kwh_per_kwp": "1400",
    "capex": "12000",
    "electricity_price_eur_kwh": "0.25",
    "export_price_eur_kwh": "0.08",
    "degradation_pct": "0.5",
    "years": 25,
    "discount_rate_pct": "3",
}


def run_result(**kwargs: object) -> ToolResult[SolarPaybackOutput]:
    params = SolarPaybackInput.model_validate({**GOLDEN, **kwargs})
    return asyncio.run(solar_payback(params, CTX))


def run(**kwargs: object) -> SolarPaybackOutput:
    return run_result(**kwargs).data


def test_golden_case() -> None:
    result = run_result()
    output = result.data

    assert output.model_dump() == {
        "annual_generation_kwh": Decimal("14000.00"),
        "self_consumed_kwh": Decimal("8000.00"),
        "exported_kwh": Decimal("6000.00"),
        "first_year_savings": Decimal("2480.00"),
        "payback_years": Decimal("4.86"),
        "npv": Decimal("29801.35"),
        "lifetime_savings": Decimal("59657.62"),
        "co2_avoided_kg": Decimal("1200.00"),
        "cashflows": None,
        "currency": "EUR",
    }
    assert result.warnings == []
    assert result.metadata_extra["source"] == "deterministic"
    assert result.metadata_extra["result_type"] == "simulation"
    assert result.metadata_extra["is_estimated"] is True
    assert result.metadata_extra["currency"] == "EUR"


def test_default_export_price_and_cashflows() -> None:
    result = run_result(export_price_eur_kwh="0", years=2, include_cashflows=True)

    assert result.data.first_year_savings == Decimal("2000.00")
    assert [cashflow.model_dump() for cashflow in result.data.cashflows or []] == [
        {
            "year": 1,
            "generation_kwh": Decimal("14000.00"),
            "self_consumed_kwh": Decimal("8000.00"),
            "exported_kwh": Decimal("6000.00"),
            "savings": Decimal("2000.00"),
            "cumulative": Decimal("2000.00"),
        },
        {
            "year": 2,
            "generation_kwh": Decimal("13930.00"),
            "self_consumed_kwh": Decimal("8000.00"),
            "exported_kwh": Decimal("5930.00"),
            "savings": Decimal("2000.00"),
            "cumulative": Decimal("4000.00"),
        },
    ]


def test_no_exports() -> None:
    output = run(pv_kwp="5", self_consumption_ratio="1")

    assert output.annual_generation_kwh == Decimal("7000.00")
    assert output.self_consumed_kwh == Decimal("7000.00")
    assert output.exported_kwh == Decimal("0.00")
    assert output.first_year_savings == Decimal("1750.00")


def test_short_horizon() -> None:
    output = run(years=5)

    assert output.lifetime_savings == Decimal("12344.28")
    assert output.payback_years == Decimal("4.86")


def test_payback_not_reached_within_horizon() -> None:
    result = run_result(capex="1000000", years=5)

    assert result.data.payback_years == Decimal("5.00")
    assert result.warnings == ["payback_not_reached"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"self_consumption_ratio": "1.2"},
        {"capex": "0"},
        {"years": 50},
        {"pv_kwp": "0"},
    ],
)
def test_invalid_input(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SolarPaybackInput.model_validate({**GOLDEN, **kwargs})
