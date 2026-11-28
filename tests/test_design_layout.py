import asyncio
from uuid import uuid4

import pytest

from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.providers.design import DesignFilters, DesignTemplate, set_design_repository
from app.tools.design.layout.schemas import DesignLayoutInput
from app.tools.design.layout.tool import layout

CTX = ToolContext(request_id="r1", company_id=str(uuid4()), scopes=frozenset({"*"}))


class FakeDesignRepository:
    def __init__(self, templates: list[DesignTemplate]):
        self.templates = templates

    async def pick(self, *, seed: str, filters: DesignFilters) -> DesignTemplate | None:
        from hashlib import sha256

        rows = [
            t
            for t in self.templates
            if (not filters.page_type or t.page_type == filters.page_type)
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


def _tpl(structure: dict[str, object], page_type: str = "landing") -> DesignTemplate:
    return DesignTemplate(
        id=uuid4(),
        source_name="a.zip",
        content_hash=uuid4().hex,
        mood="modern",
        page_type=page_type,
        mode="light",
        palette={
            "background": "#fff",
            "text": "#111",
            "primary": "#00f",
            "secondary": "#555",
            "tertiary": "#999",
            "border": "#ddd",
            "radius": "8px",
            "shadow": "none",
        },
        typography={
            "heading": "Inter",
            "body": "Inter",
            "mono": "Mono",
            "weights": [400],
            "scale_ratio": 1.25,
            "fallback_stack": {},
        },
        structure=structure,
        extracted_by="deterministic",
    )


def test_layout_normalizes_unknown_sections():
    set_design_repository(
        FakeDesignRepository(
            [
                _tpl(
                    {
                        "sections": [
                            {"kind": "hero", "purpose": "intro", "elements": ["h1"]},
                            "weird",
                            {"kind": "footer"},
                        ],
                        "raw_sections": ["legacy"],
                    }
                )
            ]
        )
    )
    res = asyncio.run(layout(DesignLayoutInput(seed="s1"), CTX))
    assert [s.kind for s in res.data.sections] == ["hero", "footer"]
    assert "weird" in res.data.raw_sections
    assert "legacy" in res.data.raw_sections


def test_layout_empty_fails():
    set_design_repository(FakeDesignRepository([]))
    with pytest.raises(ToolError) as err:
        asyncio.run(layout(DesignLayoutInput(seed="s1"), CTX))
    assert err.value.code == ErrorCode.PROVIDER_UNAVAILABLE
