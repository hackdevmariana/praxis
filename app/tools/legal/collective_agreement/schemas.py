from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class CollectiveAgreementInput(BaseModel):
    cnae: str = Field(pattern=r"^\d{2}\.?\d{2}$")
    province: str = Field(min_length=2, max_length=80)
    year: int = Field(ge=2020, le=2030)
    activity_description: str | None = Field(default=None, max_length=500)


class AgreementAlternative(BaseModel):
    agreement_name: str
    code: str
    confidence: Decimal
    reason: str


class CollectiveAgreementOutput(BaseModel):
    agreement_name: str | None
    code: str | None
    scope: str | None
    cnae: str
    province: str
    year: int
    minimum_annual_salary: Decimal | None
    annual_working_hours: int | None
    vacation_days: int | None
    valid_from: date | None
    valid_to: date | None
    confidence: Decimal
    alternatives: list[AgreementAlternative]
    needs_review: bool
