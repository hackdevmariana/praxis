from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator


class AccountingSnapshotInput(BaseModel):
    date_from: date
    date_to: date
    account_number: int | None = Field(default=None, ge=1, le=9999999999)
    include_entries: bool = True

    @model_validator(mode="after")
    def validate_dates(self) -> "AccountingSnapshotInput":
        if self.date_to < self.date_from:
            raise ValueError("date_to no puede ser anterior a date_from")
        return self


class AccountingAccount(BaseModel):
    number: int
    name: str
    group: str | None = None
    debit: Decimal
    credit: Decimal
    balance: Decimal


class LedgerEntry(BaseModel):
    entry_id: str
    entry_number: int
    line: int
    date: date
    description: str
    account: int
    debit: Decimal
    credit: Decimal


class AccountingSnapshotOutput(BaseModel):
    period_start: date
    period_end: date
    currency: str = Field(min_length=3, max_length=3)
    accounts: list[AccountingAccount]
    entries: list[LedgerEntry]
    account_count: int = Field(ge=0)
    entry_count: int = Field(ge=0)
    total_debit: Decimal
    total_credit: Decimal
    net_balance: Decimal
    has_more: bool
