from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class DesignPaletteInput(BaseModel):
    seed: str | None = Field(default=None, min_length=1, max_length=128)
    mode: Literal["light", "dark"] | None = None
    mood: (
        Literal[
            "modern",
            "minimal",
            "brutalist",
            "editorial",
            "corporate",
            "playful",
            "luxury",
            "retro",
            "technical",
        ]
        | None
    ) = None
    contrast: Literal["aa", "aaa", "none"] = "aa"
    exclude_ids: list[UUID] = Field(default_factory=list[UUID])


class PaletteRoles(BaseModel):
    background: str
    text: str
    primary: str
    secondary: str
    tertiary: str
    border: str
    radius: str
    shadow: str


class DesignPaletteOutput(BaseModel):
    template_id: UUID
    seed: str
    mode: str | None
    mood: str | None
    palette: PaletteRoles
    contrast_ratio_bg_text: float | None
