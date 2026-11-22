from decimal import Decimal

from app.context import ToolContext
from app.money import quantize_money
from app.registry import tool
from app.result import ToolResult, tool_result
from app.tools.finance.kpi_status.schemas import (
    KpiDirection,
    KpiStatusInput,
    KpiStatusItem,
    KpiStatusItemInput,
    KpiStatusOutput,
)


def _q(value: Decimal | None) -> Decimal | None:
    return None if value is None else quantize_money(value)


def _has_thresholds(item: KpiStatusItemInput) -> bool:
    return all(
        value is not None
        for value in (item.green_min, item.green_max, item.yellow_min, item.yellow_max)
    )


def _threshold_signal(item: KpiStatusItemInput, value: Decimal) -> str:
    assert item.green_min is not None
    assert item.green_max is not None
    assert item.yellow_min is not None
    assert item.yellow_max is not None
    if item.green_min <= value <= item.green_max:
        return "green"
    if item.yellow_min <= value <= item.yellow_max:
        return "yellow"
    return "red"


def _target_signal(value: Decimal, target: Decimal, direction: KpiDirection) -> str:
    tolerance = abs(target) * Decimal("0.1")
    if direction is KpiDirection.higher_is_better:
        if value >= target:
            return "green"
        if value >= target - tolerance:
            return "yellow"
        return "red"
    if value <= target:
        return "green"
    if value <= target + tolerance:
        return "yellow"
    return "red"


def _gap(
    value: Decimal, target: Decimal, direction: KpiDirection
) -> tuple[Decimal, Decimal | None]:
    raw_gap = value - target if direction is KpiDirection.higher_is_better else target - value
    gap = quantize_money(raw_gap)
    gap_pct = None if target == 0 else quantize_money(gap / abs(target) * 100)
    return gap, gap_pct


@tool(
    name="finance.kpi_status",
    version="0.1.0",
    title="Clasificar KPIs con semáforo",
    permissions=["finance.read"],
    data_classification="business",
    read_only=True,
    idempotent=True,
    requires_confirmation=False,
    mcp_description=(
        "Clasifica KPIs aportados en green, yellow o red usando umbrales explícitos o, "
        "si no se aportan, una banda del 10% alrededor del objetivo según la dirección del KPI."
    ),
)
async def kpi_status(params: KpiStatusInput, ctx: ToolContext) -> ToolResult[KpiStatusOutput]:
    items: list[KpiStatusItem] = []
    missing_threshold = False
    undefined_ratio = False

    for item in params.kpis:
        value = quantize_money(item.value)
        target = _q(item.target)
        if _has_thresholds(item):
            signal = _threshold_signal(item, value)
            threshold_source = "thresholds"
        elif target is not None:
            signal = _target_signal(value, target, item.direction)
            threshold_source = "target"
        else:
            signal = None
            threshold_source = None
            missing_threshold = True

        if target is None:
            gap = None
            gap_pct = None
        else:
            gap, gap_pct = _gap(value, target, item.direction)
            if target == 0:
                undefined_ratio = True

        items.append(
            KpiStatusItem(
                name=item.name,
                value=value,
                target=target,
                direction=item.direction,
                signal=signal,
                threshold_source=threshold_source,
                gap_to_target=gap,
                gap_pct=gap_pct,
            )
        )

    warnings: list[str] = []
    if missing_threshold:
        warnings.append("missing_threshold")
    if undefined_ratio:
        warnings.append("undefined_ratio")

    return tool_result(
        KpiStatusOutput(
            kpis=items,
            green_count=sum(item.signal == "green" for item in items),
            yellow_count=sum(item.signal == "yellow" for item in items),
            red_count=sum(item.signal == "red" for item in items),
            unclassified_count=sum(item.signal is None for item in items),
        ),
        warnings=warnings,
        metadata_extra={
            "source": "user_input",
            "source_type": "user_input",
            "result_type": "analysis",
            "is_estimated": True,
            "confidence": 0.8,
            "legal_disclaimer_required": True,
        },
    )
