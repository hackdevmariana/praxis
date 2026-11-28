from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

SectionKind = Literal[
    "navbar",
    "hero",
    "logo_strip",
    "features",
    "how_it_works",
    "pricing",
    "testimonials",
    "stats",
    "team",
    "gallery",
    "faq",
    "cta",
    "contact",
    "sidebar",
    "breadcrumbs",
    "footer",
]


class DesignLayoutInput(BaseModel):
    seed: str | None = Field(default=None, min_length=1, max_length=128)
    page_type: Literal["landing", "dashboard", "mobile", "docs"] | None = None
    exclude_ids: list[UUID] = Field(default_factory=list[UUID])


class LayoutSection(BaseModel):
    kind: SectionKind
    purpose: str = ""
    elements: list[str] = Field(default_factory=list)


class DesignLayoutOutput(BaseModel):
    template_id: UUID
    seed: str
    page_type: str | None
    sections: list[LayoutSection]
    raw_sections: list[str] = Field(default_factory=list)
