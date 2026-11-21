import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel

from app.tools.legal.collective_agreement.schemas import AgreementAlternative

DATASET_PATH = Path(__file__).resolve().parents[3] / "data" / "regcon_agreements.json"
CONFIDENCE = {"exact": "0.95", "prefix": "0.70", "province": "0.55"}


class YearlyTable(BaseModel):
    minimum_annual_salary: Decimal
    annual_working_hours: int
    vacation_days: int


class Agreement(BaseModel):
    code: str
    agreement_name: str
    scope: str
    cnaes: list[str]
    provinces: list[str]
    valid_from: date
    valid_to: date
    activity_keywords: list[str] = []
    tables: dict[int, YearlyTable]


class RegconDataset(BaseModel):
    dataset_version: str
    snapshot_date: date
    agreements: list[Agreement]


@dataclass(frozen=True, slots=True)
class AgreementMatch:
    agreement: Agreement | None
    table: YearlyTable | None
    alternatives: tuple[AgreementAlternative, ...]
    confidence: Decimal
    warnings: tuple[str, ...]
    needs_review: bool


@lru_cache(maxsize=1)
def load_dataset() -> RegconDataset:
    return RegconDataset.model_validate_json(DATASET_PATH.read_text(encoding="utf-8"))


def normalize_cnae(value: str) -> str:
    return value.replace(".", "").strip()


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(plain.casefold().split())


def _similarity(agreement: Agreement, activity_description: str) -> float:
    target = _normalize(activity_description)
    terms = [_normalize(term) for term in agreement.activity_keywords]
    terms.append(_normalize(agreement.scope))
    scores: list[float] = []
    for term in terms:
        if term in target:
            scores.append(1.0)
        else:
            scores.append(SequenceMatcher(None, target, term).ratio() * 0.5)
    return max(scores, default=0.0)


def _matches(agreement: Agreement, cnae: str, province: str, level: str) -> bool:
    if level == "exact":
        return cnae in agreement.cnaes and province in agreement.provinces
    if level == "prefix":
        return (
            any(code != "*" and code.startswith(cnae[:2]) for code in agreement.cnaes)
            and province in agreement.provinces
        )
    return "*" in agreement.cnaes and (
        "*" in agreement.provinces or province in agreement.provinces
    )


def _no_match() -> AgreementMatch:
    return AgreementMatch(
        agreement=None,
        table=None,
        alternatives=(),
        confidence=Decimal("0.00"),
        warnings=("no_match",),
        needs_review=True,
    )


def find_agreement(
    dataset: RegconDataset,
    cnae: str,
    province: str,
    year: int,
    activity_description: str | None,
) -> AgreementMatch:
    candidates = [
        agreement
        for agreement in dataset.agreements
        if agreement.valid_from.year <= year <= agreement.valid_to.year
    ]
    warnings: list[str] = []
    if not candidates:
        pool = [
            agreement
            for agreement in dataset.agreements
            if cnae in agreement.cnaes and province in agreement.provinces
        ]
        if not pool:
            return _no_match()
        latest = max(agreement.valid_to for agreement in pool)
        candidates = [agreement for agreement in pool if agreement.valid_to == latest]
        warnings.append("outdated_agreement")

    sector_known = any(
        code != "*" and code.startswith(cnae[:2])
        for agreement in candidates
        for code in agreement.cnaes
    )
    level_matches: list[Agreement] = []
    level = "exact"
    for candidate_level in ("exact", "prefix", "province"):
        if candidate_level == "province" and not sector_known:
            continue
        level_matches = [
            agreement
            for agreement in candidates
            if _matches(agreement, cnae, province, candidate_level)
        ]
        if level_matches:
            level = candidate_level
            break
    else:
        return _no_match()

    if level == "prefix":
        warnings.append("cnae_prefix_match")
    elif level == "province":
        warnings.append("province_match")

    confidence = Decimal("0.70") if "outdated_agreement" in warnings else Decimal(CONFIDENCE[level])
    needs_review = False
    alternatives: list[AgreementAlternative] = []
    selected = level_matches[0]
    if len(level_matches) > 1:
        if activity_description:
            ranked = sorted(
                level_matches,
                key=lambda agreement: _similarity(agreement, activity_description),
                reverse=True,
            )
            selected = ranked[0]
            if (
                len(ranked) > 1
                and _similarity(selected, activity_description)
                - _similarity(ranked[1], activity_description)
                < 0.1
            ):
                needs_review = True
        else:
            needs_review = True
        confidence = Decimal("0.70")
        alternatives = [
            AgreementAlternative(
                agreement_name=agreement.agreement_name,
                code=agreement.code,
                confidence=confidence,
                reason="otra coincidencia de CNAE y provincia",
            )
            for agreement in level_matches
            if agreement.code != selected.code
        ]

    table = None
    if selected.tables:
        table_year = year if year in selected.tables else max(selected.tables)
        table = selected.tables[table_year]

    return AgreementMatch(
        agreement=selected,
        table=table,
        alternatives=tuple(alternatives),
        confidence=confidence,
        warnings=tuple(warnings),
        needs_review=needs_review,
    )
