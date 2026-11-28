from app.context import ToolContext
from app.errors import ErrorCode, ToolError
from app.providers.design import DesignFilters, get_design_repository
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.design._tokens import pick_template, resolve_seed
from app.tools.design.typography.schemas import (
    DesignTypographyInput,
    DesignTypographyOutput,
    TypographyTokens,
)


@tool(
    name="design.typography",
    version="1.0.0",
    title="Tipografía de diseño",
    permissions=["design.read"],
    data_classification="public",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Devuelve pairing tipográfico desde plantillas. "
        "Determinista con seed; sin seed genera uno y lo devuelve."
    ),
)
async def typography(
    params: DesignTypographyInput, ctx: ToolContext
) -> ToolResult[DesignTypographyOutput]:
    seed = resolve_seed(params.seed)
    repo = get_design_repository(ctx)
    tpl = await pick_template(
        repo,
        seed=seed,
        filters=DesignFilters(mood=params.mood, exclude_ids=tuple(params.exclude_ids)),
        contrast="none",
    )
    if tpl is None:
        raise ToolError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            "No hay plantillas de diseño disponibles para los filtros indicados.",
        )
    t = tpl.typography
    tokens = TypographyTokens(
        heading=str(t.get("heading", "Inter")),
        body=str(t.get("body", "Inter")),
        mono=str(t.get("mono", "JetBrains Mono")),
        weights=[int(w) for w in t.get("weights", [400, 600, 700]) if isinstance(w, (int, float))],
        scale_ratio=float(t.get("scale_ratio", 1.25)),
        fallback_stack={str(k): str(v) for k, v in dict(t.get("fallback_stack", {})).items()},
    )
    result = DesignTypographyOutput(template_id=tpl.id, seed=seed, mood=tpl.mood, typography=tokens)
    return tool_result(
        result,
        metadata_extra={
            "source": "design_templates_db",
            "source_type": "database",
            "result_type": "design_tokens",
            "seed": seed,
            "is_estimated": False,
        },
        summary=f"Tipografía {tokens.heading}/{tokens.body} seed={seed}",
    )
