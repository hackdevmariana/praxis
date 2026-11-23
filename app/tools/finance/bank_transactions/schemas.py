from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class BankTransactionsInput(BaseModel):
    account_id: str = Field(min_length=1, max_length=128)
    date_from: date | None = None
    date_to: date | None = None
    limit: int = Field(default=100, ge=1, le=1000)

    @model_validator(mode="after")
    def validate_dates(self) -> "BankTransactionsInput":
        if (
            self.date_from is not None
            and self.date_to is not None
            and self.date_to < self.date_from
        ):
            raise ValueError("date_to no puede ser anterior a date_from")
        return self


class BankTransaction(BaseModel):
    transaction_id: str = Field(min_length=1, max_length=256)
    booking_date: date
    value_date: date | None = None
    amount: Decimal
    currency: str = Field(min_length=3, max_length=3)
    description: str
    counterparty: str | None = None
    bank_code: str | None = None
    status: Literal["booked"] = "booked"


class BankTransactionsOutput(BaseModel):
    account_id: str
    currency: str = Field(min_length=3, max_length=3)
    transactions: list[BankTransaction]
    transaction_count: int = Field(ge=0)
    inflow_count: int = Field(ge=0)
    outflow_count: int = Field(ge=0)
    inflow_total: Decimal
    outflow_total: Decimal
    net_total: Decimal
    last_updated: date | None = None
