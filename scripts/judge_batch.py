"""묶음 판정. 기준 검토는 하지 않는다.

  PYTHONPATH=src python scripts/judge_batch.py runs/batch100 --workers 4
"""

from __future__ import annotations

import argparse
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

ROOT = Path(__file__).resolve().parents[1]
JUDGMENTS = ROOT / "labels" / "judge" / "gpt_judgments.jsonl"
_WRITE = threading.Lock()


def judged_ids(path: Path, version: str, tag: str) -> set[str]:
    if not path.exists():
        return set()
    out = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("tag") == tag and row.get("criteria_version") == version and row.get("run_id"):
            out.add(row["run_id"])
    return out


def judge_dir(batch_dir: Path, workers: int = 4, tag: str = "batch100") -> None:
    load_dotenv(ROOT / ".env")
    cfg = load_config(ROOT / "config.yaml")
    store = DataStore.from_config(cfg, ROOT)
    model, version = settings(cfg)
    criteria = load_criteria(version)
    done = judged_ids(JUDGMENTS, criteria.version, tag)
    traces = []
    for path in sorted(batch_dir.glob("*.json")):
        trace = Trace.model_validate(json.loads(path.read_text(encoding="utf-8")))
        if trace.error:
            continue
        if trace.run_id not in done:
            traces.append(trace)
    print(f"판정 모델 {model} · 기준 {criteria.version} · 전체 기록 {len(list(batch_dir.glob('*.json')))} · 건너뜀 {len(done)} · 판정 {len(traces)}")
    if not traces:
        return

    original = gpt_judge._append

    def locked(path: Path, row: dict) -> None:
        with _WRITE:
            original(path, row)

    gpt_judge._append = locked
    raw = gpt_judge.OpenAIClient(model)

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

    client = RetryClient(raw)

    def one(trace: Trace) -> dict:
        bundle = {k: v for k, v in build_bundle(store, trace).items() if not str(k).startswith("_")}
        row = gpt_judge.judge_one(client, model, criteria, bundle, JUDGMENTS, tag=tag, review_path=None, human=None)
        out = row["output"]
        return {"run_id": trace.run_id, "final": out["final"], "first": out.get("first_cause"), "usage": row.get("usage") or {}}

    rows = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(one, t) for t in traces]
        for fut in as_completed(futs):
            row = fut.result()
            rows.append(row)
            print(f"{row['run_id'][:8]} {row['final']} {row['first'] or ''}", flush=True)
    tin = sum(int(r["usage"].get("input_tokens") or 0) for r in rows)
    tout = sum(int(r["usage"].get("output_tokens") or 0) for r in rows)
    fail = sum(1 for r in rows if r["final"] == "FAIL")
    print(f"이번 판정 {len(rows)}건 · 실패 {fail} · 통과 {len(rows) - fail} · 입력 토큰 {tin} · 출력 토큰 {tout}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("batch_dir", type=Path)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--tag", default="batch100")
    args = ap.parse_args()
    judge_dir(args.batch_dir, args.workers, tag=args.tag)


if __name__ == "__main__":
    main()
