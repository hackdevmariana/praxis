from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AuditWebBasicInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=8)
    timeout_ms: int = Field(default=8000, ge=1000, le=20000)
    check_tls: bool = True


class TlsInfo(BaseModel):
    enabled: bool
    valid: bool | None
    issuer: str | None
    expires_at: datetime | None
    days_remaining: int | None


class AuditIssue(BaseModel):
    severity: Literal["low", "medium", "high"]
    code: str
    message: str


class AuditWebBasicOutput(BaseModel):
    url: str
    status_code: int | None
    response_time_ms: int | None
    tls: TlsInfo
    headers_present: dict[str, bool]
    score: int = Field(ge=0, le=100)
    issues: list[AuditIssue]
    checked_at: datetime
