from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class KpiDirection(StrEnum):
    higher_is_better = "higher_is_better"
    lower_is_better = "lower_is_better"


class KpiStatusItemInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    value: Decimal
    target: Decimal | None = None
    direction: KpiDirection = KpiDirection.higher_is_better
    green_min: Decimal | None = None
    green_max: Decimal | None = None
    yellow_min: Decimal | None = None
    yellow_max: Decimal | None = None

    @model_validator(mode="after")
    def validate_thresholds(self) -> "KpiStatusItemInput":
        threshold_values = (
            self.green_min,
            self.green_max,
            self.yellow_min,
            self.yellow_max,
        )
        present = [value is not None for value in threshold_values]
        if any(present) and not all(present):
            raise ValueError("Los umbrales deben indicarse los cuatro o ninguno")
        if all(present):
            assert self.green_min is not None
            assert self.green_max is not None
            assert self.yellow_min is not None
            assert self.yellow_max is not None
            if self.green_min > self.green_max or self.yellow_min > self.yellow_max:
                raise ValueError("Los mínimos no pueden superar a los máximos")
            if not (self.green_max < self.yellow_min or self.yellow_max < self.green_min):
                raise ValueError("Los rangos green y yellow no pueden solaparse")
        return self


class KpiStatusInput(BaseModel):
    kpis: list[KpiStatusItemInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_names(self) -> "KpiStatusInput":
        names = [kpi.name for kpi in self.kpis]
        if len(names) != len(set(names)):
            raise ValueError("Los nombres de KPI deben ser únicos")
        return self


class KpiStatusItem(BaseModel):
    name: str
    value: Decimal
    target: Decimal | None
    direction: KpiDirection
    signal: str | None
    threshold_source: str | None
    gap_to_target: Decimal | None
    gap_pct: Decimal | None


class KpiStatusOutput(BaseModel):
    kpis: list[KpiStatusItem]
    green_count: int
    yellow_count: int
    red_count: int
    unclassified_count: int
