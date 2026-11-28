import asyncio
from typing import cast
from uuid import uuid4

import pytest

from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.providers.design import DesignFilters, DesignTemplate, set_design_repository
from app.tools.design.palette.schemas import DesignPaletteInput
from app.tools.design.palette.tool import palette

COMPANY = str(uuid4())
CTX = ToolContext(request_id="r1", company_id=COMPANY, scopes=frozenset({"*"}))


class FakeDesignRepository:
    def __init__(self, templates: list[DesignTemplate]):
        self.templates = templates

    async def pick(self, *, seed: str, filters: DesignFilters) -> DesignTemplate | None:
        from hashlib import sha256

        rows = [t for t in self.templates if self._ok(t, filters)]
        if not rows:
            return None
        rows.sort(key=lambda t: (t.content_hash, str(t.id)))
        idx = int(sha256(seed.encode()).hexdigest(), 16) % len(rows)
        return rows[idx]

    async def get(self, template_id: object) -> DesignTemplate | None:
        return next((t for t in self.templates if t.id == template_id), None)

    async def count(self, *, filters: DesignFilters) -> int:
        return len([t for t in self.templates if self._ok(t, filters)])

    async def upsert(self, template: DesignTemplate) -> DesignTemplate:
        self.templates.append(template)
        return template

    @staticmethod
    def _ok(t: DesignTemplate, f: DesignFilters) -> bool:
        if f.mood and t.mood != f.mood:
            return False
        if f.page_type and t.page_type != f.page_type:
            return False
        if f.mode and t.mode != f.mode:
            return False
        return not (f.exclude_ids and t.id in f.exclude_ids)


def _tpl(**kw: object) -> DesignTemplate:
    base: dict[str, object] = dict(
        id=uuid4(),
        source_name="a.zip",
        content_hash=kw.pop("content_hash", uuid4().hex),
        mood=kw.pop("mood", "modern"),
        page_type=kw.pop("page_type", "landing"),
        mode=kw.pop("mode", "light"),
        palette=kw.pop(
            "palette",
            {
                "background": "#ffffff",
                "text": "#111111",
                "primary": "#2563eb",
                "secondary": "#64748b",
                "tertiary": "#94a3b8",
                "border": "#e5e7eb",
                "radius": "8px",
                "shadow": "0 1px 2px rgba(0,0,0,0.05)",
            },
        ),
        typography=kw.pop(
            "typography",
            {
                "heading": "Inter",
                "body": "Inter",
                "mono": "JetBrains Mono",
                "weights": [400, 700],
                "scale_ratio": 1.25,
                "fallback_stack": {},
            },
        ),
        structure=cast(
            dict[str, object],
            kw.pop(
                "structure",
                cast(object, {"sections": [{"kind": "hero", "purpose": "", "elements": []}]}),
            ),
        ),
        extracted_by="deterministic",
    )
    base.update(kw)
    return DesignTemplate(
        id=base["id"],  # type: ignore[arg-type]
        source_name=base["source_name"],  # type: ignore[arg-type]
        content_hash=base["content_hash"],  # type: ignore[arg-type]
        mood=base["mood"],  # type: ignore[arg-type]
        page_type=base["page_type"],  # type: ignore[arg-type]
        mode=base["mode"],  # type: ignore[arg-type]
        palette=base["palette"],  # type: ignore[arg-type]
        typography=base["typography"],  # type: ignore[arg-type]
        structure=base["structure"],  # type: ignore[arg-type]
        extracted_by=base["extracted_by"],  # type: ignore[arg-type]
    )


def test_palette_same_seed_is_deterministic():
    set_design_repository(
        FakeDesignRepository([_tpl(content_hash="aaa"), _tpl(content_hash="bbb")])
    )
    a = asyncio.run(palette(DesignPaletteInput(seed="brand-a"), CTX))
    b = asyncio.run(palette(DesignPaletteInput(seed="brand-a"), CTX))
    assert a.data.template_id == b.data.template_id
    assert a.data.seed == "brand-a"
    assert a.metadata_extra["seed"] == "brand-a"


def test_palette_without_seed_returns_generated_seed():
    set_design_repository(FakeDesignRepository([_tpl()]))
    res = asyncio.run(palette(DesignPaletteInput(), CTX))
    assert res.data.seed
    assert res.metadata_extra["seed"] == res.data.seed


def test_palette_no_templates_fails_closed():
    set_design_repository(FakeDesignRepository([]))
    with pytest.raises(ToolError) as err:
        asyncio.run(palette(DesignPaletteInput(seed="x"), CTX))
    assert err.value.code == ErrorCode.PROVIDER_UNAVAILABLE
