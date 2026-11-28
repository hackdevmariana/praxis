import asyncio
from uuid import uuid4

from app.context import ToolContext
from app.providers.design import DesignFilters, DesignTemplate, set_design_repository
from app.tools.design.system.schemas import DesignSystemInput
from app.tools.design.system.tool import system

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
            and (not filters.page_type or t.page_type == filters.page_type)
            and (not filters.mode or t.mode == filters.mode)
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
        content_hash="abc123",
        mood="corporate",
        page_type="landing",
        mode="light",
        palette={
            "background": "#ffffff",
            "text": "#0f172a",
            "primary": "#1d4ed8",
            "secondary": "#475569",
            "tertiary": "#94a3b8",
            "border": "#e2e8f0",
            "radius": "12px",
            "shadow": "0 2px 8px rgba(0,0,0,0.08)",
        },
        typography={
            "heading": "IBM Plex Sans",
            "body": "IBM Plex Sans",
            "mono": "IBM Plex Mono",
            "weights": [400, 600],
            "scale_ratio": 1.2,
            "fallback_stack": {},
        },
        structure={"sections": [{"kind": "navbar"}, {"kind": "hero"}, {"kind": "footer"}]},
        extracted_by="deterministic",
    )


def test_system_brand_key_is_stable():
    set_design_repository(FakeDesignRepository([_tpl()]))
    a = asyncio.run(system(DesignSystemInput(brand_key="acme"), CTX))
    b = asyncio.run(system(DesignSystemInput(brand_key="acme"), CTX))
    assert a.data.template_id == b.data.template_id
    assert a.data.seed == "acme"
    assert a.data.palette.primary == "#1d4ed8"
    assert [s.kind for s in a.data.sections] == ["navbar", "hero", "footer"]


def test_system_random_without_seed_returns_seed():
    set_design_repository(FakeDesignRepository([_tpl()]))
    res = asyncio.run(system(DesignSystemInput(), CTX))
    assert res.data.seed
    assert res.metadata_extra["seed"] == res.data.seed
