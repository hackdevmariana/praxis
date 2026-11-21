from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class CheapestHoursInput(BaseModel):
    date: date
    hours_needed: int = Field(ge=1, le=24)
    zone: str = "peninsula"
    component: str = "total"
    contiguous: bool = True
    consumption_kwh: Decimal | None = Field(default=None, gt=0)


class SelectedHour(BaseModel):
    hour: int
    price_eur_kwh: Decimal


class CheapestHoursOutput(BaseModel):
    date: date
    hours_needed: int
    contiguous: bool
    start_hour: int
    end_hour: int
    selected_hours: list[SelectedHour]
    avg_price: Decimal
    max_price: Decimal
    estimated_cost: Decimal | None
