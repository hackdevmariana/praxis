from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel


class Zone(StrEnum):
    peninsula = "peninsula"
    canarias = "canarias"
    baleares = "baleares"
    ceuta = "ceuta"
    melilla = "melilla"


class Component(StrEnum):
    total = "total"
    energy = "energy"


class PvpcInput(BaseModel):
    date: date
    zone: Zone = Zone.peninsula
    component: Component = Component.total


class HourPrice(BaseModel):
    hour: int
    price_eur_kwh: Decimal


class PvpcOutput(BaseModel):
    date: date
    zone: Zone
    component: Component
    hours: list[HourPrice]
    min_price: Decimal
    min_hour: int
    max_price: Decimal
    max_hour: int
    avg_price: Decimal
