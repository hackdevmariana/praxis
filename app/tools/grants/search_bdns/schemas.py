from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class GrantSort(StrEnum):
    relevance = "relevance"
    deadline = "deadline"
    amount_desc = "amount_desc"
    amount_asc = "amount_asc"


class SearchBdnsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str | None = Field(default=None, min_length=2)
    cnae: str | None = Field(default=None, pattern=r"^\d{2,4}$")
    province: str | None = Field(default=None, min_length=2)
    min_amount: Decimal | None = Field(default=None, ge=0)
    max_amount: Decimal | None = Field(default=None, ge=0)
    deadline_after: date | None = None
    sort: GrantSort = GrantSort.relevance
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=50)


class GrantItem(BaseModel):
    grant_id: str
    title: str
    organ: str
    deadline: date | None
    amount_min: Decimal | None
    amount_max: Decimal | None
    status: Literal["open", "closed"]
    url: str


class SearchBdnsOutput(BaseModel):
    grants: list[GrantItem]
    total: int
    page: int
    page_size: int
    retrieved_at: datetime
