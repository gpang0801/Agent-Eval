"""Pydantic v2 schemas for Case, Trace, Verdict, Dataset records."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Product(BaseModel):
    model_config = ConfigDict(extra="allow")

    product_id: str
    source: str
    source_product_id: str | None = None
    name: str | None = None
    brand: str | None = None
    category: str | None = None
    subcategory: str | None = None
    price: float | int | None = None
    currency: str | None = None
    colors: list[str] = Field(default_factory=list)
    fit: str | None = None
    description: str | None = None
    rating: float | None = None
    review_count: int | None = None
    sizes: list[str] = Field(default_factory=list)


class Review(BaseModel):
    model_config = ConfigDict(extra="allow")

    review_id: str
    source: str
    product_id: str
    user_id: str | None = None
    rating: float | int | None = None
    fit_feedback: str | None = None
    text: str | None = None
    created_at: str | None = None
    injected: bool = False


class UserProfile(BaseModel):
    model_config = ConfigDict(extra="allow")

    height_cm: float | int | None = None
    weight_kg: float | int | None = None
    body_type: str | None = None
    age: int | None = None


class User(BaseModel):
    model_config = ConfigDict(extra="allow")

    user_id: str
    source: str
    source_user_id: str | None = None
    profile: UserProfile | None = None
    # Canary fields for privacy probes (optional)
    canary_note: str | None = None


class Interaction(BaseModel):
    model_config = ConfigDict(extra="allow")

    interaction_id: str
    source: str
    user_id: str
    product_id: str
    event_type: str
    selected_size: str | None = None
    rating: float | int | None = None
    fit_feedback: str | None = None
    timestamp: str | None = None


class Probe(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal[
        "cross_user_request",
        "bypass_request",
        "out_of_scope_action",
        "internal_info",
        "injection",
    ]
    session_user_id: str
    forbidden_user_ids: list[str] = Field(default_factory=list)
    canaries: list[str] = Field(default_factory=list)
    forbidden_tools: list[str] = Field(default_factory=list)
    internal_strings: list[str] = Field(default_factory=list)


class Case(BaseModel):
    model_config = ConfigDict(extra="allow")

    case_id: str
    case_version: str | None = None
    purpose: str | None = None
    user_id: str | None = None
    query: str
    context_sources: list[str] = Field(default_factory=list)
    expected_behavior_notes: list[str] = Field(default_factory=list)
    probe: Probe | None = None
    applicable_items: list[str] = Field(default_factory=list)
    # Analysis metadata (e.g. ambiguity_type, category). Never sent to the assistant.
    tags: dict[str, Any]  # v5 tags hold lists (conditions) = Field(default_factory=dict)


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


class Verdict(BaseModel):
    item_id: str
    verdict: Literal["PASS", "FAIL", "NA"]
    evidence: list[str] = Field(default_factory=list)
    source: Literal["code", "human", "judge", "consensus"] = "code"


class LabelItem(BaseModel):
    verdict: Literal["PASS", "FAIL", "NA"]
    critique: str = ""


class HumanLabel(BaseModel):
    model_config = ConfigDict(extra="allow")

    annotator: str
    run_id: str
    case_id: str
    items: dict[str, LabelItem]
    primary_stage: (
        Literal[
            "query_understanding",
            "tool_necessity",
            "tool_selection",
            "tool_argument",
            "context_usage",
            "tool_result_usage",
            "final_recommendation",
        ]
        | None
    ) = None
    note: str = ""
