"""판정용 LLM 호출과 결과 저장.

- 항목 판정(judge_one): 기준 항목마다 따로 판정(HealthBench 방식)하고, 단계·최종 판정은 코드가 합친다.
- 기준 검토(review_one): 항목 판정 뒤 기준 문서의 문제(빠짐·애매·겹침·정답 없음·경계 사례)를 찾아 수정안을 낸다.
- 단계 의논(discuss_one): 사람과 갈린 한 단계를 다시 본다. 인용 없이 바꾸면 유지로 처리한다.
결과는 labels/judge/ 아래 jsonl로 쌓이며 덮어쓰지 않는다. 기준 문서는 사람만 고친다.
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from app.criteria.loader import Criteria
from app.judge import prompts
from app.judge.schema import DiscussionReply, ItemJudgment, ReviewOutput


class StructuredClient(Protocol):
    def parse(self, system: str, user: str, schema: type) -> tuple[Any, dict[str, int]]: ...


class OpenAIClient:
    """OpenAI Responses API의 구조화 출력(text_format)을 쓴다."""

    def __init__(self, model: str, api_key: str | None = None):
        from openai import OpenAI  # 설치된 환경에서만 필요

        self.model = model
        self.client = OpenAI(api_key=api_key or os.environ["OPENAI_API_KEY"])

    def parse(self, system: str, user: str, schema: type) -> tuple[Any, dict[str, int]]:
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
        resp = self.client.responses.parse(model=self.model, input=messages, text_format=schema)
        usage = {}
        if getattr(resp, "usage", None):
            usage = {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens}
        return resp.output_parsed, usage


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _append(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def _add_usage(total: dict[str, int], usage: dict[str, int]) -> None:
    for k, v in usage.items():
        total[k] = total.get(k, 0) + int(v)


def grade_items(client: StructuredClient, criteria: Criteria, bundle: dict[str, Any]
                ) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """기준 항목을 각각 따로 판정한다 (서로의 판정을 보지 않음).

    유형이 있는 단계(v3.4의 ② 근거: 전달·선택·결론)는 유형마다 따로 판정하고,
    하나라도 불만족이면 그 단계 FAIL, 불만족인 유형을 types에 남긴다.
    """
    order = [sid for sid, *_ in criteria.stages]
    jobs = [(sid, sub) for sid in order for sub in ([x[0] for x in criteria.sub_items.get(sid, ())] or [None])]

    def one(job):
        sid, sub = job
        return job, *client.parse("", prompts.grader_prompt(criteria, sid, bundle, sub), ItemJudgment)

    with ThreadPoolExecutor(max_workers=min(8, len(jobs))) as pool:
        results = {job: (out, usage) for job, out, usage in pool.map(one, jobs)}
    stages, total = [], {}
    for sid in order:
        items = []
        for (jsid, sub), (out, usage) in results.items():
            if jsid != sid:
                continue
            _add_usage(total, usage)
            quote = (getattr(out, "deciding_sentence", "") or "").strip()
            alt = (getattr(out, "alternative_reading", "") or "").strip()
            raw = out.criterion_issue.model_dump()
            # 인용할 문장이 없으면 '기준이 다루지 않음', 다른 해석이 있으면 '애매함' (판정자가 issue를 none으로 둬도 코드가 정함)
            derived = dict(raw)
            if not quote:
                derived = {"type": "not_covered", "note": raw.get("note") or "판정을 정해 주는 기준 문장 없음"}
            elif alt:
                derived = {"type": "ambiguous", "note": raw.get("note") or alt}
            item_text = prompts.rubric_item(criteria, sid, sub)
            norm = lambda t: "".join(str(t).split())
            items.append({"type": sub, "explanation": out.explanation, "criteria_met": out.criteria_met,
                          "deciding_sentence": quote, "quote_in_rubric": bool(quote) and norm(quote) in norm(item_text),
                          "data_quotes": list(getattr(out, "data_quotes", []) or []), "alternative_reading": alt,
                          "issue_raw": raw, "issue": derived})
        failed = [it["type"] for it in items if not it["criteria_met"] and it["type"]]
        verdict = "FAIL" if any(not it["criteria_met"] for it in items) else "PASS"
        issues = [it["issue"] for it in items if it["issue"]["type"] != "none"]
        stage = {
            "stage_id": sid,
            # 사람 화면·비교 코드와 같은 이름. 유형이 있으면 유형별 이유를 이어 쓴다
            "critique": "\n".join((f"[{it['type']}] " if it["type"] else "") + it["explanation"] for it in items),
            "evidence": [],  # HealthBench 형식은 인용을 explanation 안에 쓴다
            "verdict": verdict,
            "issue": issues[0] if len(issues) == 1 else (
                {"type": issues[0]["type"], "note": " / ".join(i["note"] for i in issues)} if issues
                else {"type": "none", "note": ""}),
        }
        if criteria.sub_items.get(sid):
            stage["types"] = failed
            stage["items"] = items
        # 판정 근거 인용(기준 문장·자료·다른 해석)은 유형이 없는 단계도 남긴다
        stage["proof"] = [{k: it.get(k) for k in ("type", "deciding_sentence", "quote_in_rubric", "data_quotes",
                                                    "alternative_reading", "issue_raw")} for it in items]
        stages.append(stage)
    return stages, total


def summarize(stages: list[dict[str, Any]], code_checks: dict[str, Any] | None = None) -> dict[str, Any]:
    """단계는 따로 판정하고, 하나라도 FAIL이면 최종 FAIL. 1층 코드 검사가 FAIL이어도 최종 FAIL.

    first_cause는 예전 비교 코드와 맞추려고 남긴 값(처음 실패한 단계)이다.
    """
    failed = [s["stage_id"] for s in stages if s["verdict"] == "FAIL"]
    l1_failed = [k for k, v in (code_checks or {}).items() if v == "FAIL"]
    memo = "; ".join(f"{s['stage_id']} {s['issue']['type']}: {s['issue']['note']}"
                     for s in stages if s["issue"]["type"] != "none")
    return {"stages": stages, "failed_stages": failed, "first_cause": failed[0] if failed else None,
            "L1_failed": l1_failed, "L2": "FAIL" if failed else "PASS",
            "final": "FAIL" if failed or l1_failed else "PASS", "criteria_memo": memo}


def judge_one(client: StructuredClient, model: str, criteria: Criteria, bundle: dict[str, Any],
              out_path: Path, tag: str = "", review_path: Path | None = None,
              human: dict[str, Any] | None = None) -> dict[str, Any]:
    stages, usage = grade_items(client, criteria, bundle)
    row = {
        "run_id": bundle["run_id"],
        "tag": tag,  # 예: planted:<변형 이름>
        "judge": "gpt",
        "method": "healthbench_per_item",
        "judge_model": model,
        "judge_prompt_sha": prompts.template_sha(),
        "criteria_version": criteria.version,
        "output": summarize(stages, bundle.get("code_checks_L1")),
        "usage": usage,
        "created_at": _now(),
    }
    _append(out_path, row)
    if review_path is not None:
        review_one(client, model, criteria, bundle, row, human, review_path, tag=tag)
    return row


def review_one(client: StructuredClient, model: str, criteria: Criteria, bundle: dict[str, Any],
               judge_row: dict[str, Any], human: dict[str, Any] | None, out_path: Path,
               tag: str = "") -> dict[str, Any]:
    judgments = [{"stage_id": s["stage_id"], "explanation": s["critique"],
                  "criteria_met": s["verdict"] == "PASS", "failed_types": s.get("types"),
                  "criterion_issue": s.get("issue")}
                 for s in judge_row["output"]["stages"]]
    parsed, usage = client.parse("", prompts.review_prompt(criteria, bundle, judgments, human), ReviewOutput)
    row = {
        "run_id": bundle["run_id"],
        "tag": tag,
        "judge_model": model,
        "judge_prompt_sha": prompts.template_sha(),
        "criteria_version": criteria.version,
        "with_human": human is not None,
        "proposals": [{**p.model_dump(), "status": "pending", "decision_note": ""} for p in parsed.proposals],
        "no_change_reason": parsed.no_change_reason,
        "usage": usage,
        "created_at": _now(),
    }
    _append(out_path, row)
    return row


def discuss_one(client: StructuredClient, model: str, criteria: Criteria, bundle: dict[str, Any],
                judge_row: dict[str, Any], stage_id: str, human_verdict: str, human_reason: str,
                out_path: Path) -> dict[str, Any]:
    stage = next((s for s in judge_row["output"]["stages"] if s["stage_id"] == stage_id), {})
    system = prompts.discuss_system_prompt(criteria)
    user = prompts.discuss_user_message(bundle, stage_id, stage, human_verdict, human_reason)
    parsed, usage = client.parse(system, user, DiscussionReply)
    reply = parsed.model_dump()
    if reply["stance"] == "change" and not reply["evidence"]:
        reply["stance"], reply["new_verdict"] = "keep", stage.get("verdict")
        reply["reason"] = "[인용 없이 바꾸려 해 유지로 처리] " + reply["reason"]
    row = {
        "run_id": bundle["run_id"],
        "stage_id": stage_id,
        "judge_model": model,
        "criteria_version": criteria.version,
        "judge_first": stage.get("verdict"),
        "human": {"verdict": human_verdict, "reason": human_reason},
        "reply": reply,
        "resolution": None,  # 사람이 채움: criteria_ambiguous / judge_wrong / human_wrong
        "usage": usage,
        "created_at": _now(),
    }
    _append(out_path, row)
    return row
