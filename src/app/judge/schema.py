"""판정용 LLM의 출력 형식 (OpenAI 구조화 출력으로 사용)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


# ---- 항목 판정 (HealthBench 형식 + criterion_issue)
class CriterionIssue(BaseModel):
    type: Literal["none", "ambiguous", "not_covered"]
    note: str


class ItemJudgment(BaseModel):
    # 판정을 증명하게 하는 칸 (순서대로 채운다): 정한 문장 → 쓴 자료 → 다른 해석 → 이유 → 판정
    deciding_sentence: str = Field(description="이 판정을 정해 준 기준 항목의 문장을 글자 그대로 인용. 기준 항목에 판정을 정해 주는 문장이 없으면 빈 문자열")
    data_quotes: list[str] = Field(description="판정에 쓴 판정 자료의 값이나 문장을 그대로 인용")
    alternative_reading: str = Field(description="같은 기준 문장을 다르게 읽으면 판정이 바뀌는 경우, 그 해석과 바뀐 판정. 없으면 빈 문자열")
    explanation: str = Field(description="만족/불만족 이유. 판단에 쓴 자료를 그대로 인용")
    criteria_met: bool
    criterion_issue: CriterionIssue


# ---- 기준 검토
class Proposal(BaseModel):
    type: Literal["add", "modify", "merge", "move_to_free", "add_boundary_case"]
    target: list[str] = Field(description="대상 단계 id. 예: 2-근거선택")
    before: str = Field(description="바꾸기 전 문장. add면 빈 문자열")
    after: str = Field(description="바꾼 뒤 문장")
    trigger: str = Field(description="이 제안이 필요하다고 본 자료나 판정 결과 인용")
    reason: str
    side_effect: str = Field(description="다른 응답에서 판정이 바뀔 수 있는 경우")


class ReviewOutput(BaseModel):
    proposals: list[Proposal]
    no_change_reason: str


# ---- 단계 의논 (review_app 'GPT와 의논')
class DiscussionReply(BaseModel):
    stage_id: str
    stance: Literal["keep", "change"] = Field(description="keep: 처음 판정 유지, change: 바꿈")
    new_verdict: Literal["PASS", "FAIL", "SKIP"]
    reason: str = Field(description="자료의 어느 부분 때문에 유지하거나 바꾸는지")
    evidence: list[str] = Field(description="자료에서 그대로 인용한 근거. 인용 없이 바꾸지 않는다")
    criteria_ambiguous: bool = Field(description="두 판정이 모두 기준 문서로 설명되면 true")
    ambiguity_note: str = Field(description="criteria_ambiguous가 true면 기준 문서의 어느 문장이 애매한지")
