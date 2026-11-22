import asyncio
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.context import ToolContext
from app.result import ToolResult
from app.tools.finance.kpi_status.schemas import KpiStatusInput, KpiStatusOutput
from app.tools.finance.kpi_status.tool import kpi_status

CTX = ToolContext(request_id="test")

BASE = {
    "kpis": [
        {"name": "revenue_growth", "value": "12", "target": "10"},
        {
            "name": "dso_days",
            "value": "45",
            "direction": "lower_is_better",
            "green_min": "0",
            "green_max": "40",
            "yellow_min": "41",
            "yellow_max": "50",
        },
        {"name": "margin_pct", "value": "18", "target": "20"},
        {"name": "defects", "value": "0", "target": "0", "direction": "lower_is_better"},
        {"name": "unknown", "value": "1"},
    ]
}


def run_result(**kwargs: object) -> ToolResult[KpiStatusOutput]:
    return asyncio.run(kpi_status(KpiStatusInput.model_validate(kwargs), CTX))


def run(**kwargs: object) -> KpiStatusOutput:
    return run_result(**kwargs).data


def test_golden_case() -> None:
    result = run_result(**BASE)
    output = result.data

    assert result.warnings == ["missing_threshold", "undefined_ratio"]
    assert output.green_count == 2
    assert output.yellow_count == 2
    assert output.red_count == 0
    assert output.unclassified_count == 1
    assert [kpi.signal for kpi in output.kpis] == [
        "green",
        "yellow",
        "yellow",
        "green",
        None,
    ]
    assert [kpi.threshold_source for kpi in output.kpis] == [
        "target",
        "thresholds",
        "target",
        "target",
        None,
    ]
    assert output.kpis[0].gap_to_target == Decimal("2.00")
    assert output.kpis[0].gap_pct == Decimal("20.00")
    assert output.kpis[2].gap_to_target == Decimal("-2.00")
    assert output.kpis[2].gap_pct == Decimal("-10.00")
    assert output.kpis[3].gap_pct is None


def test_target_fallback_red() -> None:
    output = run(kpis=[{"name": "growth", "value": "5", "target": "10"}])

    assert output.kpis[0].signal == "red"
    assert output.kpis[0].gap_to_target == Decimal("-5.00")
    assert output.kpis[0].gap_pct == Decimal("-50.00")


def test_lower_is_better_yellow_band() -> None:
    output = run(
        kpis=[
            {
                "name": "dso",
                "value": "55",
                "target": "50",
                "direction": "lower_is_better",
            }
        ]
    )

    assert output.kpis[0].signal == "yellow"
    assert output.kpis[0].gap_to_target == Decimal("-5.00")


def test_thresholds_take_precedence_over_target() -> None:
    output = run(
        kpis=[
            {
                "name": "dso",
                "value": "45",
                "target": "10",
                "green_min": "0",
                "green_max": "40",
                "yellow_min": "41",
                "yellow_max": "50",
            }
        ]
    )

    assert output.kpis[0].signal == "yellow"
    assert output.kpis[0].threshold_source == "thresholds"
    assert output.kpis[0].gap_to_target == Decimal("35.00")


def test_metadata() -> None:
    result = run_result(**BASE)

    assert result.metadata_extra == {
        "source": "user_input",
        "source_type": "user_input",
        "result_type": "analysis",
        "is_estimated": True,
        "confidence": 0.8,
        "legal_disclaimer_required": True,
    }


def test_invalid_inputs() -> None:
    with pytest.raises(ValidationError):
        KpiStatusInput.model_validate({"kpis": []})

    with pytest.raises(ValidationError):
        KpiStatusInput.model_validate(
            {"kpis": [{"name": "A", "value": "1"}, {"name": "A", "value": "2"}]}
        )

    with pytest.raises(ValidationError):
        KpiStatusInput.model_validate(
            {"kpis": [{"name": "A", "value": "1", "green_min": "0", "green_max": "10"}]}
        )

    with pytest.raises(ValidationError):
        KpiStatusInput.model_validate(
            {
                "kpis": [
                    {
                        "name": "A",
                        "value": "5",
                        "green_min": "0",
                        "green_max": "10",
                        "yellow_min": "5",
                        "yellow_max": "20",
                    }
                ]
            }
        )
