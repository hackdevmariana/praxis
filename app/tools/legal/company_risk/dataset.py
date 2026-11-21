import unicodedata
from datetime import date
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel

DATASET_PATH = Path(__file__).resolve().parents[3] / "data" / "company_risk_signals.json"


class RiskEntry(BaseModel):
    source: str
    type: str
    date: date
    description: str
    severity: str
    url: str | None


class CompanyRecord(BaseModel):
    name: str
    cif: str
    signals: list[RiskEntry]


class CompanyRiskDataset(BaseModel):
    dataset_version: str
    snapshot_date: date
    companies: list[CompanyRecord]


@lru_cache(maxsize=1)
def load_dataset() -> CompanyRiskDataset:
    return CompanyRiskDataset.model_validate_json(DATASET_PATH.read_text(encoding="utf-8"))


def normalize_name(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(plain.casefold().split())


def find_company(
    dataset: CompanyRiskDataset, cif: str | None, company_name: str
) -> CompanyRecord | None:
    if cif:
        for company in dataset.companies:
            if company.cif == cif:
                return company
    target = normalize_name(company_name)
    for company in dataset.companies:
        if normalize_name(company.name) == target:
            return company
    return None
