from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class DesignTypographyInput(BaseModel):
    seed: str | None = Field(default=None, min_length=1, max_length=128)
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
    exclude_ids: list[UUID] = Field(default_factory=list[UUID])


class TypographyTokens(BaseModel):
    heading: str
    body: str
    mono: str
    weights: list[int] = Field(default_factory=list[int])
    scale_ratio: float = 1.25
    fallback_stack: dict[str, str] = Field(default_factory=dict)


class DesignTypographyOutput(BaseModel):
    template_id: UUID
    seed: str
    mood: str | None
    typography: TypographyTokens
