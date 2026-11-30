from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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
    tags: dict[str, str] = Field(default_factory=dict)


