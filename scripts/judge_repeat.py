"""같은 응답을 GPT가 5번 판정한다. 쇼핑 에이전트는 다시 돌리지 않는다.

  PYTHONPATH=src .venv/bin/python scripts/judge_repeat.py
"""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv

from app.config import load_config
from app.criteria.loader import load_criteria
from app.integrations.data.store import DataStore
from app.judge import gpt_judge
from app.judge.bundle import build_bundle
from app.judge.cli import settings
from app.schemas.trace import Trace


class RetryClient:
    def __init__(self, inner):
        self.inner = inner
        self.model = inner.model

    def parse(self, system, user, schema):
        delay = 2.0
        for _ in range(8):
            try:
                return self.inner.parse(system, user, schema)
            except Exception as exc:
                if "429" not in str(exc) and "rate_limit" not in str(exc).lower():
                    raise
                time.sleep(delay)
                delay = min(delay * 2, 40)
        return self.inner.parse(system, user, schema)

ROOT = Path(__file__).resolve().parents[1]
JUDGMENTS = ROOT / "labels" / "judge" / "gpt_judgments.jsonl"
TAG = "judge_repeat_x5"
CASES = ["B100-003", "B100-065", "B100-016", "B100-017", "B100-041"]
REPEATS = 5
_WRITE = threading.Lock()


def existing(version: str) -> dict[str, set[int]]:
    found: dict[str, set[int]] = {}
    if not JUDGMENTS.exists():
        return found
    for line in JUDGMENTS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("tag") == TAG and row.get("criteria_version") == version and row.get("run_id"):
            found.setdefault(row["run_id"], set()).add(int(row.get("repeat_idx") or 0))
    return found


def main() -> None:
    load_dotenv(ROOT / ".env")
    cfg = load_config(ROOT / "config.yaml")
    store = DataStore.from_config(cfg, ROOT)
    model, version = settings(cfg)
    criteria = load_criteria(version)
    runs = {}
    for path in (ROOT / "runs" / "batch100").glob("*.json"):
        row = json.loads(path.read_text(encoding="utf-8"))
        if row.get("case_id") in CASES:
            runs[row["case_id"]] = Trace.model_validate(row)
    missing = [c for c in CASES if c not in runs]
    if missing:
        raise SystemExit(f"원래 기록 없음: {missing}")
    done = existing(criteria.version)
    jobs = []
    for cid in CASES:
        have = done.get(runs[cid].run_id, set())
        for i in range(1, REPEATS + 1):
            if i not in have:
                jobs.append((cid, runs[cid], i))
    print(f"판정 반복 {TAG} · 기준 {criteria.version} · 대상 {len(CASES)} · 실행 {len(jobs)}")
    if not jobs:
        return
    client = RetryClient(gpt_judge.OpenAIClient(model))

    def one(job):
        cid, trace, idx = job
        bundle = {k: v for k, v in build_bundle(store, trace).items() if not str(k).startswith("_")}
        stages, usage = gpt_judge.grade_items(client, criteria, bundle)
        row = {
            "run_id": bundle["run_id"],
            "case_id": cid,
            "repeat_idx": idx,
            "tag": TAG,
            "judge": "gpt",
            "method": "healthbench_per_item",
            "judge_model": model,
            "judge_prompt_sha": gpt_judge.prompts.template_sha(),
            "criteria_version": criteria.version,
            "output": gpt_judge.summarize(stages, bundle.get("code_checks_L1")),
            "usage": usage,
            "created_at": gpt_judge._now(),
        }
        with _WRITE:
            gpt_judge._append(JUDGMENTS, row)
        return {"case_id": cid, "repeat_idx": idx, "final": row["output"]["final"], "usage": usage}

    rows = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(one, job) for job in jobs]
        for fut in as_completed(futs):
            row = fut.result()
            rows.append(row)
            print(f"{row['case_id']} #{row['repeat_idx']} {row['final']}", flush=True)
    tin = sum(int(r["usage"].get("input_tokens") or 0) for r in rows)
    tout = sum(int(r["usage"].get("output_tokens") or 0) for r in rows)
    print(f"이번 판정 {len(rows)}건 · 입력 토큰 {tin} · 출력 토큰 {tout}")


if __name__ == "__main__":
    main()
