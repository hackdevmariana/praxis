from collections.abc import Mapping
from typing import Any

from app.sim.pipeline import PipelineSpec, PipelineStep


def _with_severance_dates(payload: dict[str, Any], _: Mapping[str, dict[str, Any]]) -> bool:
    return bool(payload.get("severance_start_date") and payload.get("severance_end_date"))


HIRING_DECISION = PipelineSpec(
    name="sim.hiring_decision",
    version="0.1.0",
    steps=(
        PipelineStep(
            name="costs",
            tool="sim.hiring_simulator",
            params=lambda payload, _: {
                "role_title": payload["role_title"],
                "headcount": payload["headcount"],
                "gross_annual_salary": payload["gross_annual_salary"],
                "employer_contribution_rate_pct": payload["employer_contribution_rate_pct"],
                "recruitment_cost_per_hire": payload["recruitment_cost_per_hire"],
                "training_cost_per_hire": payload["training_cost_per_hire"],
                "expected_annual_revenue_per_employee": payload[
                    "expected_annual_revenue_per_employee"
                ],
                "gross_margin_pct": payload["gross_margin_pct"],
                "ramp_up_months": payload["ramp_up_months"],
                "currency": payload["currency"],
            },
        ),
        PipelineStep(
            name="severance",
            tool="legal.severance_calc",
            when=_with_severance_dates,
            params=lambda payload, _: {
                "start_date": payload["severance_start_date"],
                "end_date": payload["severance_end_date"],
                "gross_annual_salary": payload["gross_annual_salary"],
                "dismissal_type": payload["dismissal_type"],
                "currency": payload["currency"],
            },
        ),
    ),
)
