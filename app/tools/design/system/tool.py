from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.providers.design import DesignFilters, get_design_repository
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.design._tokens import (
    contrast_ratio,
    normalize_structure,
    pick_template,
    resolve_seed,
)
from app.tools.design.layout.schemas import LayoutSection
from app.tools.design.palette.schemas import PaletteRoles
from app.tools.design.system.schemas import DesignSystemInput, DesignSystemOutput
from app.tools.design.typography.schemas import TypographyTokens


@tool(
    name="design.system",
    version="1.0.0",
    title="Sistema de diseño",
    permissions=["design.read"],
    data_classification="public",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Devuelve sistema de diseño completo desde una misma plantilla. "
        "Usa brand_key o seed; sin seed genera uno y lo devuelve."
    ),
)
async def system(params: DesignSystemInput, ctx: ToolContext) -> ToolResult[DesignSystemOutput]:
    seed = resolve_seed(params.seed, params.brand_key)
    repo = get_design_repository(ctx)
    tpl = await pick_template(
        repo,
        seed=seed,
        filters=DesignFilters(
            mood=params.mood,
            page_type=params.page_type,
            mode=params.mode,
            exclude_ids=tuple(params.exclude_ids),
        ),
        contrast=params.contrast,
    )
    if tpl is None:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            "No hay plantillas de diseño disponibles para los filtros indicados.",
        )
    p = tpl.palette
    t = tpl.typography
    sections, raw_sections = normalize_structure(tpl.structure)
    result = DesignSystemOutput(
        template_id=tpl.id,
        seed=seed,
        brand_key=params.brand_key,
        mode=tpl.mode,
        mood=tpl.mood,
        page_type=tpl.page_type,
        palette=PaletteRoles(
            background=str(p.get("background", "#ffffff")),
            text=str(p.get("text", "#111111")),
            primary=str(p.get("primary", "#2563eb")),
            secondary=str(p.get("secondary", "#64748b")),
            tertiary=str(p.get("tertiary", "#94a3b8")),
            border=str(p.get("border", "#e5e7eb")),
            radius=str(p.get("radius", "8px")),
            shadow=str(p.get("shadow", "0 1px 2px rgba(0,0,0,0.05)")),
        ),
        typography=TypographyTokens(
            heading=str(t.get("heading", "Inter")),
            body=str(t.get("body", "Inter")),
            mono=str(t.get("mono", "JetBrains Mono")),
            weights=[
                int(w) for w in t.get("weights", [400, 600, 700]) if isinstance(w, (int, float))
            ],
            scale_ratio=float(t.get("scale_ratio", 1.25)),
            fallback_stack={str(k): str(v) for k, v in dict(t.get("fallback_stack", {})).items()},
        ),
        sections=[LayoutSection(**s) for s in sections],
        raw_sections=raw_sections,
    )
    ratio = contrast_ratio(result.palette.text, result.palette.background)
    return tool_result(
        result,
        metadata_extra={
            "source": "design_templates_db",
            "source_type": "database",
            "result_type": "design_system",
            "seed": seed,
            "brand_key": params.brand_key,
            "is_estimated": False,
            "contrast_ratio_bg_text": ratio,
        },
        summary=f"Sistema de diseño {tpl.mood or 'mixed'} seed={seed}",
    )
