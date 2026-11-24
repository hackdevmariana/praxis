from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

from pydantic import BaseModel

from app.context import ToolContext
from app.errors import ToolError
from app.execution import execute_by_name
from app.sim.models import StepTrace

StepParams = Callable[[dict[str, Any], Mapping[str, dict[str, Any]]], dict[str, Any]]
StepCondition = Callable[[dict[str, Any], Mapping[str, dict[str, Any]]], bool]


@dataclass(frozen=True, slots=True)
class PipelineStep:
    name: str
    tool: str
    params: StepParams
    when: StepCondition | None = None


@dataclass(frozen=True, slots=True)
class PipelineSpec:
    name: str
    version: str
    steps: Sequence[PipelineStep]


async def run_pipeline(
    spec: PipelineSpec,
    params: BaseModel,
    ctx: ToolContext,
) -> tuple[list[StepTrace], dict[str, dict[str, Any]]]:
    payload = params.model_dump(mode="json")
    outputs: dict[str, dict[str, Any]] = {}
    traces: list[StepTrace] = []

    for step in spec.steps:
        if step.when is not None and not step.when(payload, outputs):
            continue
        try:
            envelope = await execute_by_name(step.tool, step.params(payload, outputs), ctx)
        except ToolError as error:
            error.details.setdefault("pipeline", spec.name)
            error.details.setdefault("step", step.name)
            raise

        metadata = cast(Mapping[str, Any], envelope["metadata"])
        retrieved_at = metadata.get("retrieved_at")
        traces.append(
            StepTrace(
                step=step.name,
                tool=step.tool,
                tool_version=str(envelope["tool_version"]),
                source=metadata.get("source"),
                source_type=metadata.get("source_type"),
                retrieved_at=str(retrieved_at) if retrieved_at is not None else None,
                result_type=metadata.get("result_type"),
                warnings=list(cast(Sequence[str], metadata.get("warnings", []))),
            )
        )
        outputs[step.name] = cast(dict[str, Any], envelope["data"])

    return traces, outputs
