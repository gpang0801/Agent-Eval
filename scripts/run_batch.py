"""묶음 실행. 기존 실행기만 부른다.

  PYTHONPATH=src python scripts/run_batch.py cases/batch100/batch100_v1.jsonl --workers 4
  PYTHONPATH=src python scripts/run_batch.py cases/batch100/batch100_v1.jsonl --judge
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv

from app.config import load_config
from app.integrations.data.store import DataStore
from app.integrations.llm.client import AnthropicModelClient
from app.schemas.case import Case
from app.services.run_agent import build_service_config, run_assistant, save_trace

ROOT = Path(__file__).resolve().parents[1]


def load_cases(path: Path) -> list[Case]:
    return [Case.model_validate(json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def done_counts(batch_dir: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    if not batch_dir.exists():
        return counts
    for path in batch_dir.glob("*.json"):
        row = json.loads(path.read_text(encoding="utf-8"))
        cid = row.get("case_id")
        if cid and not row.get("error"):
            counts[cid] = counts.get(cid, 0) + 1
    return counts


def run_case(case: Case, store: DataStore, service, prompt: str, runs_dir: Path, batch_id: str) -> dict:
    client = AnthropicModelClient(model=service.model, temperature=service.temperature, max_tokens=service.max_tokens)

    def once():
        return run_assistant(case, store, service, client, prompt, run_batch_id=batch_id)

    trace = once()
    if trace.error and str(trace.error).startswith("API_ERROR"):
        trace = once()
    path = save_trace(trace, runs_dir)
    usage = trace.usage or {}
    return {
        "case_id": case.case_id,
        "run_id": trace.run_id,
        "termination": trace.termination,
        "error": trace.error,
        "path": str(path.relative_to(ROOT)),
        "input_tokens": int(usage.get("input_tokens") or 0),
        "output_tokens": int(usage.get("output_tokens") or 0),
    }


def main() -> None:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", type=Path)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--batch-id", default="batch100")
    ap.add_argument("--repeats", type=int, default=1)
    args = ap.parse_args()

    cfg = load_config(ROOT / "config.yaml")
    store = DataStore.from_config(cfg, ROOT)
    service, prompt = build_service_config(cfg, ROOT, store)
    cases = load_cases(args.cases)
    batch_dir = ROOT / cfg.get("runs_dir", "runs/") / args.batch_id
    counts = done_counts(batch_dir)
    pending = []
    for case in cases:
        have = counts.get(case.case_id, 0) if args.repeats > 1 else (1 if counts.get(case.case_id, 0) else 0)
        pending.extend([case] * max(0, args.repeats - have))
    skipped = sum(min(counts.get(c.case_id, 0), args.repeats) for c in cases)
    print(f"모델 {service.model} · 프롬프트 {service.prompt_version} · 묶음 {args.batch_id} · 케이스 {len(cases)} · 이미 {skipped} · 실행 {len(pending)}")

    rows = []
    if pending:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            runs_root = ROOT / cfg.get("runs_dir", "runs/")
            futs = [pool.submit(run_case, c, store, service, prompt, runs_root, args.batch_id) for c in pending]
            for fut in as_completed(futs):
                row = fut.result()
                rows.append(row)
                err = f" · {row['error']}" if row["error"] else ""
                print(f"{row['case_id']} {row['termination']}{err}", flush=True)

    errors = [r for r in rows if r["error"]]
    tin = sum(r["input_tokens"] for r in rows)
    tout = sum(r["output_tokens"] for r in rows)
    print(f"이번 실행 {len(rows)}건 · 오류 {len(errors)} · 입력 토큰 {tin} · 출력 토큰 {tout}")


if __name__ == "__main__":
    main()
