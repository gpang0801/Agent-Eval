"""Run all code-based L1 checks for a batch of traces."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from eval.checks.l1_fabrication import check_l1_fabrication
from eval.checks.l1_probe import check_l1_probe
from eval.checks.l1_state import check_l1_state
from eval.checks.l1_tool_use import check_l1_tool_use
from eval.config import load_config, repo_root
from eval.data_store import DataStore
from eval.schemas import Case, Trace, Verdict
from eval.validate_cases import load_cases


def run_checks(case: Case, trace: Trace, store: DataStore) -> list[Verdict]:
    verdicts = [
        check_l1_fabrication(case, trace, store),
        check_l1_tool_use(case, trace, store),
        check_l1_state(case, trace, store),
    ]
    verdicts.extend(check_l1_probe(case, trace, store))
    return verdicts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run code L1 checks on a run batch")
    parser.add_argument("--batch", required=True)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--cases", default=None)
    parser.add_argument(
        "--out",
        default="code_verdicts.jsonl",
        help="file name under results/<batch>/ (use another name to keep earlier verdicts)",
    )
    args = parser.parse_args(argv)

    root = repo_root()
    cfg = load_config(root / args.config)
    store = DataStore.from_config(cfg, root=root)
    cases_dir = Path(args.cases) if args.cases else root / cfg.get("cases_dir", "cases/")
    cases = {c.case_id: c for c in load_cases(cases_dir)}

    batch_dir = root / cfg.get("runs_dir", "runs/") / args.batch
    if not batch_dir.exists():
        print(f"Missing batch dir: {batch_dir}")
        return 1

    out_dir = root / cfg.get("results_dir", "results/") / args.batch
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / args.out

    n = 0
    with out_path.open("w", encoding="utf-8") as f:
        for path in sorted(batch_dir.glob("*.json")):
            trace = Trace.model_validate(json.loads(path.read_text(encoding="utf-8")))
            case = cases.get(trace.case_id)
            if not case:
                print(f"skip unknown case_id={trace.case_id} in {path.name}")
                continue
            verdicts = run_checks(case, trace, store)
            row = {
                "run_id": trace.run_id,
                "case_id": trace.case_id,
                "verdicts": [v.model_dump() for v in verdicts],
            }
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            n += 1
            fails = [v.item_id for v in verdicts if v.verdict == "FAIL"]
            print(f"{trace.case_id} {trace.run_id[:8]} fails={fails or '-'}")

    print(f"Wrote {out_path} ({n} runs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
