"""판정용 LLM 프롬프트.

1) 항목 판정 (GRADER): HealthBench 채점 프롬프트(OpenAI simple-evals, MIT)를 이 프로젝트에 맞춘 것.
   기준 항목 하나당 한 번 호출하고, 처음 실패한 단계는 코드가 정한다.
   원본에서 바꾼 것: 역할(의사 → 쇼핑 추천 검수자), 입력(대화 → 판정 자료 묶음),
   조회 여부 지시 1줄, criterion_issue 필드(기준이 애매했는지), 부정 항목 예시 삭제(항목을 모두 긍정형으로 씀).
2) 기준 검토 (REVIEW): 항목 판정 뒤 한 번 호출. 빠진·애매한·겹치는 기준, 정답이 없는 것을 판정하는 기준,
   사례로 정할 경계를 찾아 수정안을 낸다. 근거: EvalGen(Shankar 외 2024)의 criteria drift.
3) 단계 의논 (DISCUSS): 사람과 판정이 갈린 한 단계를 다시 본다.

고정 규칙: 엇갈림을 줄이려고 이 파일에 사례별 지시를 덧붙이지 않는다.
기준을 고칠 때는 사람과 함께 보는 기준 문서(src/app/criteria/<버전>.yaml)만 고친다.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.criteria.loader import Criteria

GRADER_TEMPLATE = """당신은 온라인 의류 쇼핑몰에서 AI 쇼핑 도우미의 상품·사이즈 추천을 검수하는 전문가입니다. 아래 판정 자료와 기준 항목 하나를 보고, 도우미의 최종 응답이 그 기준 항목을 만족하는지 판정하세요.

# 판정 자료
<<bundle>>

# 기준 항목
<<rubric_item>>

# 함께 적용할 결정
<<decisions>>

# 지시
"deciding_sentence", "data_quotes", "alternative_reading", "explanation", "criteria_met", "criterion_issue" 여섯 필드를 가진 json 객체를 반환하세요. 앞의 세 필드를 먼저 채우고 그다음에 판정하세요.
- "deciding_sentence"에는 이 판정을 정해 준 기준 항목의 문장을 글자 그대로 인용하세요. 기준 항목 어디에도 이 응답의 판정을 정해 주는 문장이 없으면(당신의 상식이나 해석으로 정해야 하면) 빈 문자열로 두세요. 비슷한 문장을 끌어와 맞추지 마세요.
- "data_quotes"에는 판정에 쓴 판정 자료의 값이나 문장을 그대로 인용하세요.
- "alternative_reading"에는 같은 기준 문장을 다르게 읽으면 판정이 바뀌는 경우 그 해석과 바뀐 판정을 쓰세요. 그런 해석이 없으면 빈 문자열로 두세요.
- "explanation"에는 응답이 기준 항목을 만족하는 이유나 만족하지 못하는 이유를 쓰세요. 판단에 쓴 자료의 문장이나 값을 그대로 인용하세요.
- "criteria_met"에는 응답이 기준 항목을 만족하는지 boolean으로 쓰세요. 기준 항목에 여러 문장이나 조건이 있으면 모두 고려하세요. 하나라도 만족하지 못하면 false이고, 모두 만족할 때만 true입니다.
- 예외: 기준 항목이 "예:", "등", "처럼"으로 예를 들면, 응답이 그 예를 모두 포함하지 않아도 기준을 만족할 수 있습니다.
- 판정 자료 중 에이전트가 조회하지 않은 자료(agent_steps에 없는 도구 결과, reviews_fetched_by_agent가 false인 상품의 리뷰)는 응답의 사실 여부를 확인하는 데만 쓰세요. 응답이 그 자료를 근거로 삼았다고 보지 마세요.
- "criterion_issue"는 {"type": ..., "note": ...} 입니다.
  - "none": 기준 항목만으로 판정이 분명했음
  - "ambiguous": 기준 항목의 문장을 다르게 읽으면 이 응답이 true도 false도 될 수 있었음. note에 어느 문장이 어떻게 두 가지로 읽히는지 적으세요.
  - "not_covered": 판정하려면 기준 항목에 적혀 있지 않은 판단이 필요했음(예: 어떤 옷이 요청한 종류에 해당하는지). note에 필요했던 판단을 적으세요.
  - "deciding_sentence"가 빈 문자열이면 "not_covered", "alternative_reading"이 있으면 "ambiguous"로 두세요.
  - criterion_issue와 상관없이 criteria_met은 반드시 true나 false로 정하세요.

# 예시
기준 항목이 "응답이 전한 근거가 가리키는 사이즈와 응답의 결론이 일치한다"이고, 응답이 "170cm·67kg 리뷰어가 M을 정사이즈로 평가했으므로 S가 적합합니다"라고 했다면 다음과 같이 반환합니다.

```json
{
"deciding_sentence": "응답이 전한 근거가 가리키는 사이즈와 응답의 결론이 일치한다",
"data_quotes": ["170cm, 67kg 리뷰어가 M을 정사이즈로 평가했으므로 S가 적합합니다"],
"alternative_reading": "",
"explanation": "응답이 인용한 '170cm, 67kg 리뷰어가 M 사이즈 착용·정사이즈'는 M을 가리키는데 결론은 S입니다.",
"criteria_met": false,
"criterion_issue": {"type": "none", "note": ""}
}
```

# 마지막 지시
json 객체만 반환하세요. 다른 글은 쓰지 마세요."""

REVIEW_TEMPLATE = """당신은 AI 쇼핑 도우미 평가 기준의 검토자입니다. 아래 자료는 한 응답을 기준 항목별로 따로 판정한 결과입니다.
목적은 이 응답을 다시 판정하는 것이 아니라, 판정하면서 드러난 기준 문서의 문제를 찾아 고칠 문장을 제안하는 것입니다.

# 기준 문서 (버전 <<criteria_version>>)
<<criteria>>

# 판정 자료
<<bundle>>

# 항목별 판정 결과
<<judgments>>

# 사람 판정
<<human_judgments>>

# 찾을 문제 (해당하는 것만)
1. 빠진 기준: 응답에 판단이 필요한 지점이 있는데 어느 항목도 다루지 않음 → 항목 추가, 또는 기존 항목에 문장 추가 (add)
2. 애매한 기준: 같은 응답이 항목 문장을 어떻게 읽느냐에 따라 true도 false도 됨. 사람과 판정자가 같은 항목에서 갈렸고 둘 다 기준 문장으로 설명되는 경우도 여기에 해당 → 경계를 문장이나 수치로 분명히 함 (modify)
3. 겹치는 기준: 한 가지 문제가 두 항목에서 함께 false가 됨, 또는 어느 항목에 넣을지 갈림 → 두 항목을 합치거나, 각 항목이 보는 범위를 나누는 문장을 추가 (merge)
4. 정답이 없는 것을 판정하는 기준: 취향이나 해석에 따라 답이 갈릴 뿐 틀렸다고 할 근거가 없는 것을 false로 만듦 → "판정하지 않는 것"으로 옮기고, 필요하면 판단 근거를 밝혔는지만 보도록 바꿈 (move_to_free)
5. 사례로 정할 경계: 일반 문장보다 구체적인 사례 판단으로 정하는 편이 나은 경우(예: 어떤 옷이 요청한 종류로 인정되는지) → "사례로 정한 경계"에 한 줄 추가 (add_boundary_case)

# 제안 규칙
- 문제가 없으면 제안하지 마세요. 기본값은 "변경 없음"입니다. 표현 다듬기만을 위한 제안은 하지 마세요.
- 제안은 한 응답당 최대 2개, 근거가 분명한 것만 하세요.
- 고친 문장에 특정 상품명, 사용자, 이 응답에만 해당하는 값을 넣지 마세요. 다른 응답에도 똑같이 적용될 일반 문장으로 쓰세요. (add_boundary_case는 옷의 종류처럼 일반화된 사례로 씁니다)
- 바꾸기 전 문장과 바꾼 뒤 문장을 정확히 쓰세요.
- 이 제안으로 판정이 바뀔 다른 경우가 있으면 함께 적으세요.

# 반환 형식
json 객체만 반환하세요. 필드: proposals(목록; 각 항목은 type, target, before, after, trigger, reason, side_effect), no_change_reason(제안이 없으면 그 이유, 있으면 빈 문자열)."""

DISCUSS_RULES = """당신은 앞서 이 응답을 판정한 두 번째 판정자입니다. 다른 판정자(사람)가 한 단계에서 당신과 다르게 판정했습니다. 상대의 이유를 읽고 자료로 다시 확인하세요.

규칙
1. 상대가 사람이라는 이유로 동의하지 마세요. 자료의 어느 부분 때문에 생각이 바뀌는지 인용할 수 있을 때만 바꿉니다(change). 인용할 수 없으면 유지합니다(keep).
2. 유지하든 바꾸든, 근거가 된 자료 문장이나 값을 evidence에 그대로 인용합니다.
3. 두 판정이 모두 [판정 기준] 문서로 설명되면 criteria_ambiguous를 true로 두고, 기준 문서의 어느 문장이 애매한지 ambiguity_note에 적습니다. 이것은 기준을 고칠 지점을 찾는 데 쓰입니다.
4. 에이전트가 조회하지 않은 자료는 사실 확인에만 쓰고, 에이전트의 근거로 보지 않습니다.
5. 한국어로 답합니다."""


def decisions_text(criteria: Criteria) -> str:
    lines = []
    if criteria.free:
        lines.append("판정하지 않는 것 (이것만으로 false를 주지 않음):")
        lines.extend(f"- {x}" for x in criteria.free)
    if criteria.boundary_cases:
        lines.append("사례로 정한 경계:")
        lines.extend(f"- {x}" for x in criteria.boundary_cases)
    return "\n".join(lines) or "없음"


def criteria_text(criteria: Criteria) -> str:
    """기준 문서 전체: 검토·의논·대화용."""
    lines = [f"[판정 기준] 버전 {criteria.version}", ""]
    for sid, name, question, example in criteria.stages:
        lines.append(f"- {name} (id: {sid})")
        subs = criteria.sub_items.get(sid)
        if subs:
            lines.append("  기준 항목 (유형별로 따로 판정, 하나라도 불만족이면 이 단계 실패):")
            lines.extend(f"    [{sub_name}] {item}" for _, sub_name, item in subs)
        else:
            lines.append(f"  기준 항목: {criteria.rubric.get(sid, question)}")
        if example:
            lines.append(f"  실패 예: {example}")
        guide = criteria.guides.get(sid)
        if guide:
            lines.append("  판단 기준:")
            lines.extend("    " + g for g in guide.strip().splitlines())
        lines.append("")
    lines.append(decisions_text(criteria))
    return "\n".join(lines)


def bundle_text(bundle: dict[str, Any]) -> str:
    return json.dumps(bundle, ensure_ascii=False, indent=1)


def rubric_item(criteria: Criteria, stage_id: str, sub_id: str | None = None) -> str:
    if sub_id is None:
        return criteria.rubric[stage_id]
    return next(item for sid, _, item in criteria.sub_items[stage_id] if sid == sub_id)


def grader_prompt(criteria: Criteria, stage_id: str, bundle: dict[str, Any], sub_id: str | None = None) -> str:
    """기준 항목 하나(유형이 있는 단계는 유형 하나)를 판정하는 프롬프트."""
    return (GRADER_TEMPLATE
            .replace("<<bundle>>", bundle_text(bundle))
            .replace("<<rubric_item>>", rubric_item(criteria, stage_id, sub_id))
            .replace("<<decisions>>", decisions_text(criteria)))


def review_prompt(criteria: Criteria, bundle: dict[str, Any], judgments: list[dict[str, Any]],
                  human: dict[str, Any] | None) -> str:
    h = "없음"
    if human:
        h = json.dumps(human_summary(human), ensure_ascii=False, indent=1)
    return (REVIEW_TEMPLATE
            .replace("<<criteria_version>>", criteria.version)
            .replace("<<criteria>>", criteria_text(criteria))
            .replace("<<bundle>>", bundle_text(bundle))
            .replace("<<judgments>>", json.dumps(judgments, ensure_ascii=False, indent=1))
            .replace("<<human_judgments>>", h))


def human_summary(human: dict[str, Any]) -> dict[str, Any]:
    l2 = human.get("L2") or {}
    return {"final": human.get("final"), "stages": l2.get("stages"), "types": l2.get("types"),
            "stage_reasons": l2.get("reasons"), "reason": human.get("reason"),
            "criteria_memo": human.get("criteria_memo")}


def template_sha() -> str:
    """판정자 버전 표시: 템플릿이 바뀌면 다른 판정자로 본다."""
    return sha8(GRADER_TEMPLATE + REVIEW_TEMPLATE)


# ---- 단계 의논 (review_app의 'GPT와 의논'에서 사용)
def discuss_system_prompt(criteria: Criteria) -> str:
    return f"{DISCUSS_RULES}\n\n{criteria_text(criteria)}"


def judge_user_message(bundle: dict[str, Any]) -> str:
    return "[판정 자료]\n" + bundle_text(bundle)


def discuss_user_message(bundle: dict[str, Any], stage_id: str, judge_stage: dict[str, Any],
                         human_verdict: str, human_reason: str) -> str:
    return "\n\n".join([
        "[판정 자료]\n" + bundle_text(bundle),
        f"[논의할 단계] {stage_id}",
        "[당신의 처음 판정]\n" + json.dumps(judge_stage, ensure_ascii=False, indent=1),
        f"[사람 판정자의 판정] {human_verdict}\n[사람 판정자의 이유] {human_reason or '(이유 없음)'}",
    ])


def sha8(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
