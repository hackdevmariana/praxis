from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel


class MarketZone(StrEnum):
    es = "es"
    pt = "pt"


class OmieInput(BaseModel):
    date: date
    zone: MarketZone = MarketZone.es


class PeriodPrice(BaseModel):
    period: int
    start_time: str
    price_eur_kwh: Decimal


class OmieOutput(BaseModel):
    date: date
    zone: MarketZone
    periods: list[PeriodPrice]
    period_count: int
    min_price: Decimal
    min_period: int
    max_price: Decimal
    max_period: int
    avg_price: Decimal
