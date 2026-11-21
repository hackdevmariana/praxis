from decimal import Decimal

from pydantic import BaseModel, Field, model_validator


class HiringSimulatorInput(BaseModel):
    role_title: str = Field(min_length=1, max_length=120)
    headcount: int = Field(ge=1, le=100)
    gross_annual_salary: Decimal = Field(gt=0, decimal_places=2)
    employer_contribution_rate_pct: Decimal = Field(
        default=Decimal("31"), ge=0, le=60, decimal_places=2
    )
    recruitment_cost_per_hire: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=2)
    training_cost_per_hire: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=2)
    expected_annual_revenue_per_employee: Decimal | None = Field(default=None, ge=0)
    gross_margin_pct: Decimal | None = Field(default=None, ge=0, le=100)
    ramp_up_months: int = Field(default=0, ge=0, le=12)
    currency: str = "EUR"

    @model_validator(mode="after")
    def retorno(self) -> "HiringSimulatorInput":
        if (self.expected_annual_revenue_per_employee is None) != (self.gross_margin_pct is None):
            raise ValueError("Aporta revenue y margin juntos")
        return self


class HiringSimulatorOutput(BaseModel):
    employer_cost_per_employee: Decimal
    total_annual_employer_cost: Decimal
    monthly_cost_per_employee: Decimal
    monthly_total_cost: Decimal
    one_off_costs: Decimal
    first_year_total_cost: Decimal
    annual_revenue_total: Decimal | None
    annual_gross_profit_total: Decimal | None
    net_annual_impact: Decimal | None
    payback_months: Decimal | None
    currency: str
