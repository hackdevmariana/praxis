from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.providers.design import DesignFilters, get_design_repository
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.design._tokens import normalize_structure, pick_template, resolve_seed
from app.tools.design.layout.schemas import DesignLayoutInput, DesignLayoutOutput, LayoutSection


@tool(
    name="design.layout",
    version="1.0.0",
    title="Estructura de página",
    permissions=["design.read"],
    data_classification="public",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Devuelve una estructura de página normalizada desde plantillas. "
        "JSON puro, sin HTML. Determinista con seed."
    ),
)
async def layout(params: DesignLayoutInput, ctx: ToolContext) -> ToolResult[DesignLayoutOutput]:
    seed = resolve_seed(params.seed)
    repo = get_design_repository(ctx)
    tpl = await pick_template(
        repo,
        seed=seed,
        filters=DesignFilters(page_type=params.page_type, exclude_ids=tuple(params.exclude_ids)),
        contrast="none",
    )
    if tpl is None:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            "No hay plantillas de diseño disponibles para los filtros indicados.",
        )
    sections, raw_sections = normalize_structure(tpl.structure)
    result = DesignLayoutOutput(
        template_id=tpl.id,
        seed=seed,
        page_type=tpl.page_type,
        sections=[LayoutSection(**s) for s in sections],
        raw_sections=raw_sections,
    )
    return tool_result(
        result,
        metadata_extra={
            "source": "design_templates_db",
            "source_type": "database",
            "result_type": "design_layout",
            "seed": seed,
            "is_estimated": False,
        },
        summary=f"Layout {tpl.page_type or 'mixed'} {len(result.sections)} secciones seed={seed}",
    )
