import asyncio
from uuid import uuid4

import pytest

from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.providers.design import DesignFilters, DesignTemplate, set_design_repository
from app.tools.design.typography.schemas import DesignTypographyInput
from app.tools.design.typography.tool import typography

CTX = ToolContext(request_id="r1", company_id=str(uuid4()), scopes=frozenset({"*"}))


class FakeDesignRepository:
    def __init__(self, templates: list[DesignTemplate]):
        self.templates = templates

    async def pick(self, *, seed: str, filters: DesignFilters) -> DesignTemplate | None:
        from hashlib import sha256

        rows = [
            t
            for t in self.templates
            if (not filters.mood or t.mood == filters.mood)
            and (not filters.exclude_ids or t.id not in filters.exclude_ids)
        ]
        if not rows:
            return None
        rows.sort(key=lambda t: (t.content_hash, str(t.id)))
        return rows[int(sha256(seed.encode()).hexdigest(), 16) % len(rows)]

    async def get(self, template_id: object) -> DesignTemplate | None:
        return None

    async def count(self, *, filters: DesignFilters) -> int:
        return 0

    async def upsert(self, template: DesignTemplate) -> DesignTemplate:
        return template


def _tpl():
    return DesignTemplate(
        id=uuid4(),
        source_name="a.zip",
        content_hash=uuid4().hex,
        mood="editorial",
        page_type="landing",
        mode="light",
        palette={
            "background": "#fff",
            "text": "#111",
            "primary": "#00f",
            "secondary": "#555",
            "tertiary": "#999",
            "border": "#ddd",
            "radius": "0",
            "shadow": "none",
        },
        typography={
            "heading": "Playfair Display",
            "body": "Source Serif 4",
            "mono": "IBM Plex Mono",
            "weights": [400, 700],
            "scale_ratio": 1.333,
            "fallback_stack": {"heading": "serif"},
        },
        structure={"sections": []},
        extracted_by="deterministic",
    )


def test_typography_deterministic():
    set_design_repository(FakeDesignRepository([_tpl()]))
    a = asyncio.run(typography(DesignTypographyInput(seed="s1"), CTX))
    b = asyncio.run(typography(DesignTypographyInput(seed="s1"), CTX))
    assert a.data.typography.heading == b.data.typography.heading
    assert a.data.seed == "s1"


def test_typography_empty_fails():
    set_design_repository(FakeDesignRepository([]))
    with pytest.raises(ToolError) as err:
        asyncio.run(typography(DesignTypographyInput(seed="s1"), CTX))
    assert err.value.code == ErrorCode.PROVIDER_UNAVAILABLE
