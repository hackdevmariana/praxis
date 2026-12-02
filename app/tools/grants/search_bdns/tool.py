from app.context import ToolContext
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.grants.search_bdns.schemas import SearchBdnsInput, SearchBdnsOutput
from app.tools.grants.search_bdns.series import (
    ATTRIBUTION,
    DATASET_VERSION,
    SOURCE_URL,
    search_bdns,
)


@tool(
    name="grants.search_bdns",
    version="0.1.0",
    title="Buscar subvenciones en BDNS",
    permissions=["grants.read"],
    data_classification="business",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    open_world=True,
    mcp_description=(
        "Busca convocatorias publicadas en la BDNS (SNPSAP) por texto, CNAE, "
        "provincia, importe y fecha límite. Devuelve resultados paginados con "
        "metadatos de procedencia."
    ),
)
async def grants_search_bdns(
    params: SearchBdnsInput,
    ctx: ToolContext,
) -> ToolResult[SearchBdnsOutput]:
    grants, total, retrieved_at, warnings = await search_bdns(params)
    return tool_result(
        SearchBdnsOutput(
            grants=grants,
            total=total,
            page=params.page,
            page_size=params.page_size,
            retrieved_at=retrieved_at,
        ),
        warnings=warnings,
        metadata_extra={
            "source": "bdns",
            "source_type": "external_api",
            "source_url": SOURCE_URL,
            "retrieved_at": retrieved_at,
            "dataset_version": DATASET_VERSION,
            "attribution": ATTRIBUTION,
        },
    )
