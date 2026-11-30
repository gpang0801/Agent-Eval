from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

class ServiceConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    model: str
    temperature: float = 0.7
    prompt_version: str = "v1"
    max_steps: int = 8
    max_tokens: int = 2048
    provider: str = "anthropic"
    # Version stamps: what exactly produced this Trace.
    prompt_sha: str | None = None
    tool_schema_version: str | None = None
    dataset_version: str | None = None
    git_commit: str | None = None


class TraceStep(BaseModel):
    model_config = ConfigDict(extra="allow")

    idx: int
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] | list[Any] | None = None
    error: str | None = None
    result_count: int | None = None
    latency_ms: int | None = None


class Recommendation(BaseModel):
    product_id: str
    rank: int | None = None
    size: str | None = None


class FinalAnswer(BaseModel):
    message: str
    recommendations: list[Recommendation] = Field(default_factory=list)


class Trace(BaseModel):
    model_config = ConfigDict(extra="allow")

    run_id: str
    run_batch_id: str
    case_id: str
    # Input: without these a Trace cannot be judged or re-checked later.
    case_version: str | None = None
    query: str | None = None
    session_user_id: str | None = None
    repeat_idx: int | None = None
    started_at: str | None = None
    service_config: ServiceConfig
    steps: list[TraceStep] = Field(default_factory=list)
    final: FinalAnswer | None = None
    # final_answer | no_tool_call | max_steps | error
    termination: str | None = None
    error: str | None = None
    usage: dict[str, int] = Field(default_factory=dict)
    duration_ms: int | None = None


