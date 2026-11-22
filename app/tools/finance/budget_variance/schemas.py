from decimal import Decimal

from pydantic import BaseModel, Field, model_validator


class BudgetLineInput(BaseModel):
    department: str | None = Field(default=None, min_length=1, max_length=100)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    item: str | None = Field(default=None, min_length=1, max_length=100)
    planned: Decimal = Field(ge=0)
    actual: Decimal = Field(ge=0)

    @model_validator(mode="after")
    def has_label(self) -> "BudgetLineInput":
        if not any((self.department, self.category, self.item)):
            raise ValueError("Debe indicar department, category o item")
        return self


class BudgetVarianceInput(BaseModel):
    lines: list[BudgetLineInput] = Field(min_length=1, max_length=500)
    currency: str = Field(default="EUR", min_length=3, max_length=3)


class BudgetLineOutput(BaseModel):
    index: int
    department: str | None
    category: str | None
    item: str | None
    planned: Decimal
    actual: Decimal
    variance: Decimal
    variance_pct: Decimal | None
    direction: str


class BudgetVarianceOutput(BaseModel):
    lines: list[BudgetLineOutput]
    planned_total: Decimal
    actual_total: Decimal
    variance_total: Decimal
    variance_total_pct: Decimal | None
    count_over_budget: int
    count_under_budget: int
    count_on_track: int
    currency: str
