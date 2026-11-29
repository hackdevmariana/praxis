from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class QrFormat(StrEnum):
    png = "png"
    svg = "svg"


class QrErrorCorrection(StrEnum):
    L = "L"
    M = "M"
    Q = "Q"
    H = "H"


class QrInput(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    size_px: int = Field(default=512, ge=64, le=2000)
    error_correction: QrErrorCorrection = QrErrorCorrection.M
    format: QrFormat = QrFormat.png
    margin_modules: int = Field(default=4, ge=0, le=10)
    track_scans: bool = False
    expires_at: datetime | None = None

    @model_validator(mode="after")
    def tracking(self) -> "QrInput":
        if self.expires_at is not None and not self.track_scans:
            raise ValueError("expires_at requiere track_scans=true")
        if self.track_scans and not self.content.startswith(("http://", "https://")):
            raise ValueError("track_scans requiere una URL http(s)")
        return self


class QrOutput(BaseModel):
    document_id: str
    path: str
    format: QrFormat
    size_px: int
    mime_type: str
    checksum_sha256: str
    deduplicated: bool
    tracking_url: str | None
    slug: str | None
