from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.clock import today


class InvoiceItem(BaseModel):
    invoice_id: str = Field(min_length=1, max_length=64)
    amount: Decimal = Field(ge=0)
    issue_date: date
    due_date: date
    paid_date: date | None = None

    @model_validator(mode="after")
    def validate_dates(self) -> "InvoiceItem":
        if self.due_date < self.issue_date:
            raise ValueError("due_date no puede ser anterior a issue_date")
        if self.paid_date is not None and self.paid_date < self.issue_date:
            raise ValueError("paid_date no puede ser anterior a issue_date")
        return self


class InvoiceAgingInput(BaseModel):
    invoices: list[InvoiceItem] = Field(min_length=1, max_length=500)
    reference_date: date = Field(default_factory=today)
    period_days: int = Field(default=365, ge=30, le=366)
    currency: str = Field(default="EUR", min_length=3, max_length=3)

    @model_validator(mode="after")
    def unique_invoice_ids(self) -> "InvoiceAgingInput":
        ids = [invoice.invoice_id for invoice in self.invoices]
        if len(ids) != len(set(ids)):
            raise ValueError("Los invoice_id deben ser únicos")
        return self


class AgingBucket(BaseModel):
    label: str
    count: int
    total: Decimal


class InvoiceAgingOutput(BaseModel):
    buckets: list[AgingBucket]
    outstanding_count: int
    outstanding_total: Decimal
    overdue_count: int
    overdue_total: Decimal
    overdue_pct: Decimal | None
    paid_count: int
    paid_total: Decimal
    total_invoiced: Decimal
    dso_estimate: Decimal | None
    reference_date: date
    currency: str
