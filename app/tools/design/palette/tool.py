from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.providers.design import DesignFilters, get_design_repository
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.design._tokens import contrast_ratio, pick_template, resolve_seed
from app.tools.design.palette.schemas import DesignPaletteInput, DesignPaletteOutput, PaletteRoles


@tool(
    name="design.palette",
    version="1.0.0",
    title="Paleta de diseño",
    permissions=["design.read"],
    data_classification="public",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Devuelve una paleta por roles desde plantillas. "
        "Determinista con seed; sin seed genera uno y lo devuelve."
    ),
)
async def palette(params: DesignPaletteInput, ctx: ToolContext) -> ToolResult[DesignPaletteOutput]:
    seed = resolve_seed(params.seed)
    repo = get_design_repository(ctx)
    tpl = await pick_template(
        repo,
        seed=seed,
        filters=DesignFilters(
            mood=params.mood,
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
    roles = PaletteRoles(
        background=str(p.get("background", "#ffffff")),
        text=str(p.get("text", "#111111")),
        primary=str(p.get("primary", "#2563eb")),
        secondary=str(p.get("secondary", "#64748b")),
        tertiary=str(p.get("tertiary", "#94a3b8")),
        border=str(p.get("border", "#e5e7eb")),
        radius=str(p.get("radius", "8px")),
        shadow=str(p.get("shadow", "0 1px 2px rgba(0,0,0,0.05)")),
    )
    ratio = contrast_ratio(roles.text, roles.background)
    result = DesignPaletteOutput(
        template_id=tpl.id,
        seed=seed,
        mode=tpl.mode,
        mood=tpl.mood,
        palette=roles,
        contrast_ratio_bg_text=ratio,
    )
    return tool_result(
        result,
        metadata_extra={
            "source": "design_templates_db",
            "source_type": "database",
            "result_type": "design_tokens",
            "seed": seed,
            "is_estimated": False,
        },
        summary=f"Paleta {tpl.mode or 'mixed'} seed={seed} ratio={ratio}",
    )
