import asyncio
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.context import ToolContext
from app.result import ToolResult
from app.tools.legal.severance_calc.schemas import SeveranceInput, SeveranceOutput
from app.tools.legal.severance_calc.tool import calculate_severance

CTX = ToolContext(request_id="test")
BASE = {
    "start_date": "2018-01-01",
    "end_date": "2026-11-13",
    "gross_annual_salary": "30000",
}


def run_result(**kwargs: object) -> ToolResult[SeveranceOutput]:
    params = SeveranceInput.model_validate({**BASE, **kwargs})
    return asyncio.run(calculate_severance(params, CTX))


def run(**kwargs: object) -> SeveranceOutput:
    return run_result(**kwargs).data


def test_golden_objective() -> None:
    output = run(dismissal_type="objective")

    assert output.days_of_service == 3238
    assert output.years_of_service == Decimal("8.87")
    assert output.indemnity_days == Decimal("177.42")
    assert output.amount == Decimal("14582.85")
    assert output.cap_applied is False
    assert output.breakdown.model_dump() == {
        "pre_2012_days": None,
        "post_2012_days": None,
        "pre_2012_period_days": None,
        "post_2012_period_days": None,
    }
    assert output.legal_reference == "Art. 53.1.b ET (20 días/año, máx. 12 mensualidades)"


def test_golden_improper_recent() -> None:
    output = run(dismissal_type="improper")

    assert output.indemnity_days == Decimal("292.75")
    assert output.amount == Decimal("24061.70")
    assert output.cap_applied is False
    assert output.breakdown.pre_2012_days is None


def test_golden_dual_tranche() -> None:
    output = run(
        start_date="2010-01-01",
        gross_annual_salary="36000",
        dismissal_type="improper",
    )

    assert output.days_of_service == 6160
    assert output.years_of_service == Decimal("16.88")
    assert output.indemnity_days == Decimal("582.31")
    assert output.amount == Decimal("57433.54")
    assert output.cap_applied is False
    assert output.breakdown.pre_2012_days == Decimal("95.18")
    assert output.breakdown.post_2012_days == Decimal("487.13")
    assert output.breakdown.pre_2012_period_days == 772
    assert output.breakdown.post_2012_period_days == 5388


def test_golden_temporary() -> None:
    output = run(
        start_date="2025-01-01",
        gross_annual_salary="24000",
        dismissal_type="temporary",
    )

    assert output.days_of_service == 681
    assert output.years_of_service == Decimal("1.87")
    assert output.indemnity_days == Decimal("22.39")
    assert output.amount == Decimal("1472.16")
    assert output.cap_applied is False


def test_objective_cap_at_360_days() -> None:
    output = run(start_date="1990-01-01", dismissal_type="objective")

    assert output.indemnity_days == Decimal("360.00")
    assert output.cap_applied is True


def test_improper_cap_at_720_days() -> None:
    output = run(start_date="2012-02-13", end_date="2060-01-01", dismissal_type="improper")

    assert output.indemnity_days == Decimal("720.00")
    assert output.cap_applied is True
    assert output.breakdown.pre_2012_days is None


def test_dual_tranche_cap_at_1260_days() -> None:
    output = run(start_date="1980-01-01", dismissal_type="improper")

    assert output.indemnity_days == Decimal("1260.00")
    assert output.cap_applied is True
    pre_period = output.breakdown.pre_2012_period_days
    assert pre_period is not None
    assert pre_period > 720


def test_cutoff_day_uses_single_tranche() -> None:
    output = run(start_date="2012-02-12", dismissal_type="improper")

    assert output.indemnity_days == Decimal("487.13")
    assert output.breakdown.model_dump() == {
        "pre_2012_days": None,
        "post_2012_days": None,
        "pre_2012_period_days": None,
        "post_2012_period_days": None,
    }


def test_post_2012_end_does_not_produce_negative_days() -> None:
    output = run(start_date="2010-01-01", end_date="2011-01-01", dismissal_type="improper")

    assert output.breakdown.pre_2012_period_days == 365
    assert output.breakdown.post_2012_period_days == 0
    assert output.breakdown.post_2012_days == Decimal("0.00")


def test_metadata() -> None:
    result = run_result(dismissal_type="objective")

    assert result.metadata_extra == {
        "source": "deterministic",
        "source_type": "deterministic",
        "result_type": "calculation",
        "is_estimated": False,
        "currency": "EUR",
        "legal_disclaimer_required": True,
    }


def test_invalid_inputs() -> None:
    with pytest.raises(ValidationError):
        SeveranceInput.model_validate(
            {**BASE, "end_date": "2018-01-01", "dismissal_type": "objective"}
        )

    with pytest.raises(ValidationError):
        SeveranceInput.model_validate(
            {**BASE, "gross_annual_salary": "0", "dismissal_type": "objective"}
        )

    with pytest.raises(ValidationError):
        SeveranceInput.model_validate(
            {**BASE, "gross_annual_salary": "1.234", "dismissal_type": "objective"}
        )

    with pytest.raises(ValidationError):
        SeveranceInput.model_validate({**BASE, "dismissal_type": "unknown"})
