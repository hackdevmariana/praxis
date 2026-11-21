from datetime import date, datetime

from pydantic import BaseModel, Field


class CompanyRiskInput(BaseModel):
    company_name: str = Field(min_length=2, max_length=200)
    cif: str | None = Field(default=None, max_length=20)
    include_borme: bool = True
    include_concursal: bool = True
    include_delinquency: bool = False


class RiskSignal(BaseModel):
    source: str
    type: str
    date: date
    description: str
    severity: str
    url: str | None


class CompanyRiskOutput(BaseModel):
    company_name: str
    cif: str | None
    risk_level: str
    score: int | None
    signals: list[RiskSignal]
    sources_checked: list[str]
    checked_at: datetime
