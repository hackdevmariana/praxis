from decimal import Decimal

from pydantic import BaseModel, Field


class FactoringSimulationInput(BaseModel):
    invoice_amount: Decimal = Field(gt=0)
    advance_pct: Decimal = Field(gt=0, le=100)
    fee_pct: Decimal = Field(ge=0, le=100)
    term_days: int = Field(ge=1, le=365)
    monthly_fee: Decimal = Field(default=Decimal("0"), ge=0)
    recourse: bool = False
    currency: str = Field(default="EUR", min_length=3, max_length=3)


class FactoringSimulationOutput(BaseModel):
    invoice_amount: Decimal
    advance_pct: Decimal
    fee_pct: Decimal
    term_days: int
    months_billed: int
    advance_amount: Decimal
    fee_amount: Decimal
    monthly_fee_total: Decimal
    total_cost: Decimal
    day0_proceeds: Decimal
    reserve_amount: Decimal
    final_proceeds: Decimal
    cost_pct: Decimal
    effective_annual_cost_pct: Decimal
    recourse: bool
    currency: str
