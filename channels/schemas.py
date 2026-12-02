from typing import Any, Literal

from pydantic import BaseModel, Field

from channels.models import ExecutionMethod, RouteStatus


class EntityRequirementSchema(BaseModel):
    name: str
    param: str
    kind: Literal["date", "money", "contact", "decimal", "unit", "text", "url"]
    prompt: str


class IntentSpec(BaseModel):
    description: str
    tool: str
    params: dict[str, Any] = Field(default_factory=dict)
    requires: list[EntityRequirementSchema] = Field(default_factory=list[EntityRequirementSchema])
    examples: list[str] = Field(default_factory=list)
    patterns: list[str] = Field(default_factory=list)


class IntentsFile(BaseModel):
    version: int
    domains: dict[str, dict[str, IntentSpec]]


class GatewayRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    tone: Literal["short"] = "short"
    language: Literal["es"] = "es"


class FallbackToolSpec(BaseModel):
    name: str
    description: str
    input_schema: dict[str, Any]


class LlmFallback(BaseModel):
    mode: Literal["client_harness"]
    instruction: str
    tools: list[FallbackToolSpec]


class GatewayResponse(BaseModel):
    request_id: str
    status: RouteStatus
    intent: str | None = None
    tool: str | None = None
    params: dict[str, Any] | None = None
    confidence: float = 0.0
    execution_method: ExecutionMethod | None = None
    match_method: str | None = None
    matched_example: str | None = None
    missing_entities: list[str] = Field(default_factory=list)
    reason: str | None = None
    message: str | None = None
    envelope: dict[str, Any] | None = None
    fallback: LlmFallback | None = None
