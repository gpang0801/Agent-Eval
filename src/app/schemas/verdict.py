from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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
