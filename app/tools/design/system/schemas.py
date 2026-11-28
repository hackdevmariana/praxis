from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.tools.design.layout.schemas import LayoutSection
from app.tools.design.palette.schemas import PaletteRoles
from app.tools.design.typography.schemas import TypographyTokens


class DesignSystemInput(BaseModel):
    seed: str | None = Field(default=None, min_length=1, max_length=128)
    brand_key: str | None = Field(default=None, min_length=1, max_length=128)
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
    page_type: Literal["landing", "dashboard", "mobile", "docs"] | None = None
    contrast: Literal["aa", "aaa", "none"] = "aa"
    exclude_ids: list[UUID] = Field(default_factory=list[UUID])


class DesignSystemOutput(BaseModel):
    template_id: UUID
    seed: str
    brand_key: str | None = None
    mode: str | None
    mood: str | None
    page_type: str | None
    palette: PaletteRoles
    typography: TypographyTokens
    sections: list[LayoutSection]
    raw_sections: list[str] = Field(default_factory=list)
