"""사람 판정과 GPT 판정 비교: 일치율과 엇갈린 단계 목록.

같은 기준 버전끼리만 비교한다. 단계 번호가 버전마다 다르기 때문이다.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.criteria.loader import Criteria
from app.judge.gpt_judge import read_jsonl


def latest_by_run(rows: list[dict[str, Any]], key=lambda r: r["run_id"]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in rows:  # 파일 순서 = 시간 순서, 뒤에 온 것이 최신
        out[key(r)] = r
    return out


def human_labels(path: Path, criteria_version: str, annotator: str = "A") -> dict[str, dict[str, Any]]:
    rows = [r for r in read_jsonl(path)
            if r.get("criteria_version") == criteria_version and r.get("annotator", "A") == annotator]
    return latest_by_run(rows)


def judge_labels(path: Path, criteria_version: str, model: str | None = None) -> dict[str, dict[str, Any]]:
    rows = [r for r in read_jsonl(path)
            if r.get("criteria_version") == criteria_version and not r.get("tag")
            and (model is None or r.get("judge_model") == model)]
    return latest_by_run(rows)


def compare(human: dict[str, dict], judge: dict[str, dict], criteria: Criteria) -> dict[str, Any]:
    order = [sid for sid, *_ in criteria.stages]
    shared = sorted(set(human) & set(judge))
    stage_total = stage_same = cause_same = final_same = 0
    type_total = type_same = 0  # 둘 다 FAIL로 본 유형 단계에서 유형 집합이 같은가
    disagreements = []
    per_stage = {sid: [0, 0] for sid in order}  # [같음, 비교 수]
    for run_id in shared:
        h, j = human[run_id], judge[run_id]
        hs = (h.get("L2") or {}).get("stages") or {}
        js = {s["stage_id"]: s for s in j["output"]["stages"]}
        for sid in order:
            hv, jv = hs.get(sid), (js.get(sid) or {}).get("verdict")
            if hv in (None, "SKIP", "NA") or jv in (None, "SKIP", "NA"):
                continue  # 둘 다 본 단계만 비교
            stage_total += 1
            per_stage[sid][1] += 1
            if hv == jv:
                stage_same += 1
                per_stage[sid][0] += 1
                ht = ((h.get("L2") or {}).get("types") or {}).get(sid)
                jt = (js.get(sid) or {}).get("types")
                if hv == "FAIL" and ht is not None and jt is not None:
                    type_total += 1
                    type_same += int(set(ht) == set(jt))
            else:
                disagreements.append({
                    "run_id": run_id, "query": h.get("query"), "stage_id": sid,
                    "human": hv, "human_reason": ((h.get("L2") or {}).get("reasons") or {}).get(sid) or h.get("reason", ""),
                    "judge": jv, "judge_critique": (js.get(sid) or {}).get("critique", ""),
                })
        h_cause = (h.get("L2") or {}).get("cause")
        cause_same += int(h_cause == j["output"].get("first_cause"))
        final_same += int(h.get("final") == j["output"].get("final"))
    n = len(shared)
    return {
        "criteria_version": criteria.version,
        "runs_compared": n,
        "runs_only_human": sorted(set(human) - set(judge)),
        "runs_only_judge": sorted(set(judge) - set(human)),
        "final_agreement": final_same / n if n else None,
        "first_cause_agreement": cause_same / n if n else None,
        "stage_agreement": stage_same / stage_total if stage_total else None,
        "type_agreement": f"{type_same}/{type_total}" if type_total else None,
        "per_stage": {sid: f"{a}/{b}" for sid, (a, b) in per_stage.items()},
        "disagreements": disagreements,
    }
