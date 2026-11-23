from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class RouteStatus(StrEnum):
    routed = "routed"
    clarify = "clarify"
    unrouted = "unrouted"


class ExecutionMethod(StrEnum):
    deterministic = "deterministic"
    semantic = "semantic"
    llm = "llm"


class MatchMethod(StrEnum):
    regex = "regex"
    fuzzy = "fuzzy"
    semantic = "semantic"


@dataclass(frozen=True, slots=True)
class EntityRequirement:
    name: str
    param: str
    kind: str
    prompt: str


@dataclass(frozen=True, slots=True)
class IntentDefinition:
    key: str
    description: str
    tool: str
    params: dict[str, Any]
    requires: tuple[EntityRequirement, ...]
    examples: tuple[str, ...]
    patterns: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RouteDecision:
    status: RouteStatus
    intent: str | None = None
    tool: str | None = None
    params: dict[str, Any] | None = None
    confidence: float = 0.0
    execution_method: ExecutionMethod | None = None
    match_method: MatchMethod | None = None
    matched_example: str | None = None
    missing_entities: tuple[str, ...] = ()
    reason: str | None = None
