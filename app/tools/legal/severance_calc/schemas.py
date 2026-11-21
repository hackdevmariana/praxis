from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class DismissalType(StrEnum):
    objective = "objective"
    improper = "improper"
    temporary = "temporary"


class SeveranceInput(BaseModel):
    start_date: date
    end_date: date
    gross_annual_salary: Decimal = Field(gt=0, decimal_places=2)
    dismissal_type: DismissalType
    currency: str = "EUR"

    @model_validator(mode="after")
    def fechas(self) -> "SeveranceInput":
        if self.end_date <= self.start_date:
            raise ValueError("end_date debe ser posterior a start_date")
        return self


class SeveranceBreakdown(BaseModel):
    pre_2012_days: Decimal | None
    post_2012_days: Decimal | None
    pre_2012_period_days: int | None
    post_2012_period_days: int | None


class SeveranceOutput(BaseModel):
    days_of_service: int
    years_of_service: Decimal
    indemnity_days: Decimal
    amount: Decimal
    cap_applied: bool
    breakdown: SeveranceBreakdown
    legal_reference: str
    currency: str
