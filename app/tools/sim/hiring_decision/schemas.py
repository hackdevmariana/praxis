from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.sim.models import CompositeResult


class HiringDecisionInput(BaseModel):
    role_title: str = Field(min_length=1, max_length=120)
    headcount: int = Field(ge=1, le=100)
    gross_annual_salary: Decimal = Field(gt=0, decimal_places=2)
    employer_contribution_rate_pct: Decimal = Field(default=Decimal("31"), ge=0, le=60)
    recruitment_cost_per_hire: Decimal = Field(default=Decimal("0"), ge=0)
    training_cost_per_hire: Decimal = Field(default=Decimal("0"), ge=0)
    expected_annual_revenue_per_employee: Decimal | None = None
    gross_margin_pct: Decimal | None = Field(default=None, ge=0, le=100)
    ramp_up_months: int = Field(default=0, ge=0, le=12)
    severance_start_date: date | None = None
    severance_end_date: date | None = None
    dismissal_type: Literal["objective", "improper", "temporary"] = "objective"
    currency: str = Field(default="EUR", min_length=3, max_length=3)

    @model_validator(mode="after")
    def coherencia(self) -> "HiringDecisionInput":
        revenue = self.expected_annual_revenue_per_employee
        margin = self.gross_margin_pct
        if (revenue is None) != (margin is None):
            raise ValueError("expected_annual_revenue_per_employee y gross_margin_pct van juntos")
        if (self.severance_start_date is None) != (self.severance_end_date is None):
            raise ValueError("severance_start_date y severance_end_date van juntos")
        if (
            self.severance_start_date is not None
            and self.severance_end_date is not None
            and self.severance_end_date <= self.severance_start_date
        ):
            raise ValueError("severance_end_date debe ser posterior a severance_start_date")
        return self


class HiringDecisionOutput(CompositeResult):
    total_annual_employer_cost: Decimal
    first_year_total_cost: Decimal
    net_annual_impact: Decimal | None
    payback_months: Decimal | None
    severance_amount: Decimal | None
    currency: str
