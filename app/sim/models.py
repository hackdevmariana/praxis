from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import BaseModel, Field

from app.errors import ErrorCode, ToolError


class StepTrace(BaseModel):
    step: str
    tool: str
    tool_version: str
    source: str | None = None
    source_type: str | None = None
    retrieved_at: str | None = None
    result_type: str | None = None
    warnings: list[str] = Field(default_factory=list)


class CompositeResult(BaseModel):
    simulator: str
    version: str
    steps: list[StepTrace]
    warnings: list[str] = Field(default_factory=list)


def collect_warnings(steps: Sequence[StepTrace]) -> list[str]:
    warnings: list[str] = []
    for step in steps:
        for warning in step.warnings:
            if warning not in warnings:
                warnings.append(warning)
    return warnings


def as_decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise ToolError(
            ErrorCode.INVALID_PARAMS,
            f"El pipeline devolvió un importe no numérico: {value!r}.",
        ) from error
