"""기준 수정 제안 모으기와 사람의 결정 기록.

제안은 gpt_reviews.jsonl에 쌓이고, 승인·거절은 proposal_decisions.jsonl에 따로 쌓인다.
승인한 제안을 기준 문서에 옮겨 적고 버전을 올리는 일은 사람이 한다.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.judge.gpt_judge import _append, read_jsonl

TYPE_KO = {
    "add": "추가(빠진 기준)",
    "modify": "수정(애매한 기준)",
    "merge": "병합(겹치는 기준)",
    "move_to_free": "자유 영역으로(정답이 없음)",
    "add_boundary_case": "경계 사례 추가",
}


def all_proposals(reviews_path: Path, decisions_path: Path, criteria_version: str | None = None
                  ) -> list[dict[str, Any]]:
    decisions = {d["proposal_id"]: d for d in read_jsonl(decisions_path)}
    out = []
    for r in read_jsonl(reviews_path):
        if r.get("tag") or (criteria_version and r.get("criteria_version") != criteria_version):
            continue
        for i, p in enumerate(r.get("proposals") or []):
            pid = f"{r['run_id'][:8]}-{r['created_at']}-{i}"
            d = decisions.get(pid)
            out.append({**p, "proposal_id": pid, "run_id": r["run_id"], "criteria_version": r["criteria_version"],
                        "status": d["decision"] if d else "pending", "decision_note": d["note"] if d else ""})
    return out


def summary(props: list[dict[str, Any]]) -> dict[str, Any]:
    by_type = Counter(p["type"] for p in props)
    by_target = Counter(t for p in props for t in p["target"])
    by_status = Counter(p["status"] for p in props)
    return {"total": len(props), "by_type": {TYPE_KO.get(k, k): v for k, v in by_type.items()},
            "by_target": dict(by_target), "by_status": dict(by_status)}


def decide(decisions_path: Path, proposal_id: str, decision: str, note: str) -> None:
    if decision not in ("approved", "rejected"):
        raise ValueError("decision은 approved 또는 rejected")
    _append(decisions_path, {"proposal_id": proposal_id, "decision": decision, "note": note,
                             "decided_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
