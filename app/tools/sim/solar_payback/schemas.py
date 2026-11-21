from decimal import Decimal

from pydantic import BaseModel, Field


class SolarPaybackInput(BaseModel):
    annual_consumption_kwh: Decimal = Field(gt=0)
    pv_kwp: Decimal = Field(gt=0)
    self_consumption_ratio: Decimal = Field(ge=0, le=1, default=Decimal("0.6"))
    specific_yield_kwh_per_kwp: Decimal = Field(gt=0, default=Decimal("1400"))
    capex: Decimal = Field(gt=0, decimal_places=2)
    electricity_price_eur_kwh: Decimal = Field(default=Decimal("0.25"), ge=0, decimal_places=5)
    export_price_eur_kwh: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=5)
    degradation_pct: Decimal = Field(default=Decimal("0.5"), ge=0, le=5)
    years: int = Field(default=25, ge=1, le=40)
    discount_rate_pct: Decimal = Field(default=Decimal("3"), ge=0, le=20)
    include_cashflows: bool = False
    currency: str = "EUR"


class CashflowYear(BaseModel):
    year: int
    generation_kwh: Decimal
    self_consumed_kwh: Decimal
    exported_kwh: Decimal
    savings: Decimal
    cumulative: Decimal


class SolarPaybackOutput(BaseModel):
    annual_generation_kwh: Decimal
    self_consumed_kwh: Decimal
    exported_kwh: Decimal
    first_year_savings: Decimal
    payback_years: Decimal
    npv: Decimal
    lifetime_savings: Decimal
    co2_avoided_kg: Decimal
    cashflows: list[CashflowYear] | None
    currency: str
