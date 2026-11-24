from decimal import Decimal

from pydantic import BaseModel, Field

from app.sim.models import CompositeResult


class SolarInvestmentInput(BaseModel):
    annual_consumption_kwh: Decimal = Field(gt=0)
    pv_kwp: Decimal = Field(gt=0)
    capex: Decimal = Field(gt=0, decimal_places=2)
    self_consumption_ratio: Decimal = Field(default=Decimal("0.6"), ge=0, le=1)
    specific_yield_kwh_per_kwp: Decimal = Field(default=Decimal("1400"), gt=0)
    electricity_price_eur_kwh: Decimal = Field(default=Decimal("0.25"), ge=0, decimal_places=5)
    export_price_eur_kwh: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=5)
    degradation_pct: Decimal = Field(default=Decimal("0.5"), ge=0, le=5)
    years: int = Field(default=25, ge=1, le=40)
    discount_rate_pct: Decimal = Field(default=Decimal("3"), ge=0, le=20)
    carbon_factor_kg_per_kwh: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="EUR", min_length=3, max_length=3)


class SolarInvestmentOutput(CompositeResult):
    payback_years: Decimal
    npv: Decimal
    first_year_savings: Decimal
    annual_generation_kwh: Decimal
    self_consumed_kwh: Decimal
    exported_kwh: Decimal
    avoided_kgco2e: Decimal
    currency: str
