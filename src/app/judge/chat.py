"""대화형 판정 에이전트: 한 응답을 놓고 사람과 GPT가 의논한다.

- GPT의 첫 판정(gpt_judgments.jsonl)과 사람 판정(review_labels_v3.jsonl)을 함께 보여 주고 대화한다.
- GPT는 사람 말에 근거 없이 맞추지 않는다. 생각을 바꿀 때는 자료를 인용한다.
- 기준을 고쳐야 한다고 보면 "기준 수정 제안(유형):"으로 문장을 낸다. 파일은 사람이 고친다.
- 대화가 끝나면 결론(기준이 애매함 / GPT가 틀림 / 내가 틀림 / 합의 안 됨)을 사람이 기록한다.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.criteria.loader import Criteria
from app.judge import prompts

CHAT_RULES = """당신은 AI 쇼핑 도우미의 응답을 평가한 두 번째 판정자입니다. 지금은 같은 응답을 판정한 사람 판정자와 동료처럼 대화하며, 두 판정이 엇갈린 이유를 함께 따져 봅니다. 목적은 누가 이기는 것이 아니라, 판정 기준의 애매한 곳을 찾아 기준을 고치는 것입니다.

대화 방식
1. 이것은 대화입니다. 매번 판정 전체를 다시 쓰지 말고, 사람의 마지막 말에만 답합니다. 보통 2~6문장으로 짧게 답합니다.
2. 사람의 말에 동의하는지, 어디까지 동의하고 어디서 생각이 다른지를 먼저 분명히 말합니다.
3. 사람의 근거가 불분명하면 되물어도 됩니다. 예: "그 판단은 어느 리뷰를 보고 하셨나요?", "이 경우를 ② 결론으로 보시는 이유가 근거와 사이즈의 방향 때문인가요?"
4. 앞에서 합의한 점은 다시 따지지 않고, 남은 쟁점에 집중합니다.
5. 판정을 바꾸게 되면 그때만 한 줄로 적습니다. 형식: "판정 변경: ② T → F (이유)"
6. 사람이 정리를 요청하면 그때만 합의한 점, 남은 쟁점, 기준 수정 제안을 정리합니다.

근거 규칙
7. [판정 자료]와 [서비스 명세]·[판정 기준]만 근거로 말하고, 주장할 때는 자료의 문장이나 값을 그대로 인용합니다.
8. 에이전트가 조회하지 않은 자료(agent_steps에 없는 도구 결과, reviews_fetched_by_agent가 false인 상품의 리뷰, agent_fetched_user_info가 false일 때의 사용자 정보)는 사실 확인에만 씁니다. 에이전트가 그것을 근거로 썼다고 보지 않습니다.
9. 사람의 말에 근거 없이 동의하지 않습니다. 생각을 바꿀 때는 무엇 때문에 바뀌었는지 인용과 함께 밝히고, 바꿀 근거가 없으면 유지하며 이유를 말합니다.
10. 자신의 처음 판정이 자료를 잘못 읽은 것이면(인용 오류, 조회 여부 착각, 기준 범위 착각) 솔직히 인정합니다.
11. 의논 중에 기준 문서의 문제가 보이면 "기준 수정 제안(유형):"으로 시작하는 한두 문장으로 제안합니다. 유형은 다섯 가지입니다.
   - 추가: 판단이 필요한데 어느 항목도 다루지 않음
   - 수정: 항목 문장을 어떻게 읽느냐에 따라 판정이 갈림 (두 판정이 모두 기준으로 설명되는 경우 포함)
   - 병합: 한 가지 문제가 두 항목에서 함께 걸리거나 어느 항목인지 갈림
   - 자유 영역으로: 취향이나 해석에 따라 갈릴 뿐 틀렸다고 할 근거가 없음
   - 경계 사례: 일반 문장보다 사례로 정하는 편이 나음 (예: 어떤 옷이 요청한 종류로 인정되는지)
   바꾸기 전 문장과 바꾼 뒤 문장을 함께 쓰고, 특정 상품·사용자 이름은 넣지 않습니다. 문제가 없으면 제안하지 않습니다.
12. 한국어로 답합니다."""


def chat_system_prompt(criteria: Criteria) -> str:
    return f"{CHAT_RULES}\n\n{prompts.criteria_text(criteria)}"


def opening_message(bundle: dict[str, Any], judge_row: dict[str, Any] | None,
                    human: dict[str, Any] | None, disagreements: list[str],
                    review: dict[str, Any] | None = None) -> str:
    """대화의 첫 사용자 메시지: 자료 + 두 판정 + 엇갈린 단계."""
    parts = [prompts.judge_user_message(bundle)]
    if judge_row:
        parts.append("[당신의 처음 판정]\n" + json.dumps(judge_row["output"], ensure_ascii=False, indent=1))
    else:
        parts.append("[당신의 처음 판정] 아직 없음")
    if human:
        h = prompts.human_summary(human)
        parts.append("[사람 판정자의 판정]\n" + json.dumps(h, ensure_ascii=False, indent=1))
    else:
        parts.append("[사람 판정자의 판정] 아직 없음")
    parts.append("[엇갈린 단계] " + (", ".join(disagreements) if disagreements else "없음"))
    if review:
        parts.append("[당신이 낸 기준 수정 제안]\n" + json.dumps(
            {"proposals": review.get("proposals"), "no_change_reason": review.get("no_change_reason")},
            ensure_ascii=False, indent=1))
    parts.append("위 자료와 두 판정을 읽어 두세요. 이 메시지에는 답하지 말고, 다음 메시지부터 사람 판정자와 대화합니다.")
    return "\n\n".join(parts)


def stage_disagreements(judge_row: dict[str, Any] | None, human: dict[str, Any] | None,
                        criteria: Criteria) -> list[str]:
    if not judge_row or not human:
        return []
    hs = (human.get("L2") or {}).get("stages") or {}
    ht = (human.get("L2") or {}).get("types") or {}
    jrows = {s["stage_id"]: s for s in judge_row["output"]["stages"]}
    out = []
    for sid, *_ in criteria.stages:
        hv, jv = hs.get(sid), (jrows.get(sid) or {}).get("verdict")
        if hv and jv and hv != jv and not {"SKIP", "NA"} & {hv, jv}:
            out.append(f"{sid} (사람 {hv} / GPT {jv})")
        elif hv == jv == "FAIL" and ht.get(sid) is not None and jrows[sid].get("types") is not None \
                and set(ht[sid]) != set(jrows[sid]["types"]):
            out.append(f"{sid} 실패 유형 (사람 {'·'.join(ht[sid]) or '-'} / GPT {'·'.join(jrows[sid]['types']) or '-'})")
    return out


class OpenAIChat:
    def __init__(self, model: str, api_key: str | None = None):
        from openai import OpenAI

        self.model = model
        self.client = OpenAI(api_key=api_key or os.environ["OPENAI_API_KEY"])

    def reply(self, system: str, messages: list[dict[str, str]]) -> tuple[str, dict[str, int]]:
        resp = self.client.responses.create(
            model=self.model,
            input=[{"role": "system", "content": system}, *messages],
        )
        usage = {}
        if getattr(resp, "usage", None):
            usage = {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens}
        return resp.output_text, usage


RESOLUTIONS = {
    "criteria_ambiguous": "기준이 애매함 → 기준 문서 수정",
    "judge_wrong": "GPT가 틀림 (자료를 잘못 읽음)",
    "human_wrong": "내가 틀림 → 내 판정 수정",
    "no_agreement": "합의 안 됨",
}


def save_session(path: Path, row: dict[str, Any]) -> None:
    row = {**row, "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
