"""Injectable design template repository."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from app.context import ToolContext
from app.errors import ErrorCode, ToolError


@dataclass(frozen=True, slots=True)
class DesignTemplate:
    id: UUID
    source_name: str
    content_hash: str
    mood: str | None
    page_type: str | None
    mode: str | None
    palette: dict[str, Any]
    typography: dict[str, Any]
    structure: dict[str, Any]
    extracted_by: str
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class DesignFilters:
    mood: str | None = None
    page_type: str | None = None
    mode: str | None = None
    exclude_ids: tuple[UUID, ...] = ()


class DesignTemplateRepository(Protocol):
    async def pick(self, *, seed: str, filters: DesignFilters) -> DesignTemplate | None: ...

    async def get(self, template_id: UUID) -> DesignTemplate | None: ...

    async def count(self, *, filters: DesignFilters) -> int: ...

    async def upsert(self, template: DesignTemplate) -> DesignTemplate: ...


class UnconfiguredDesignTemplateRepository:
    async def pick(self, *, seed: str, filters: DesignFilters) -> DesignTemplate | None:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            "El repositorio de plantillas de diseño no está configurado.",
        )

    async def get(self, template_id: UUID) -> DesignTemplate | None:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            "El repositorio de plantillas de diseño no está configurado.",
        )

    async def count(self, *, filters: DesignFilters) -> int:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            "El repositorio de plantillas de diseño no está configurado.",
        )

    async def upsert(self, template: DesignTemplate) -> DesignTemplate:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            "El repositorio de plantillas de diseño no está configurado.",
        )


_repository: DesignTemplateRepository = UnconfiguredDesignTemplateRepository()


def get_design_repository(ctx: ToolContext) -> DesignTemplateRepository:
    return _repository


def set_design_repository(repository: DesignTemplateRepository | None) -> None:
    global _repository
    _repository = repository or UnconfiguredDesignTemplateRepository()
