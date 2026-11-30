"""Re-export of the tool loop, plus the batch command `python -m eval.assistant`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.integrations.llm.client import AnthropicModelClient, MockModelClient, ModelClient
from app.services.run_agent import (
    build_service_config,
    run_assistant,
    save_trace,
)
from eval.config import load_config, repo_root
from eval.data_store import DataStore
from eval.validate_cases import load_cases

__all__ = [
    "AnthropicModelClient",
    "MockModelClient",
    "ModelClient",
    "build_service_config",
    "run_assistant",
    "save_trace",
    "main",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run shopping assistant on cases")
    parser.add_argument("--cases", default=None)
    parser.add_argument("--batch", required=True, help="run_batch_id")
    parser.add_argument("--n-runs", type=int, default=1)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--mock-script", default=None, help="JSON script for MockModelClient")
    parser.add_argument("--case-id", default=None, help="Optional single case filter")
    args = parser.parse_args(argv)

    root = repo_root()
    cfg = load_config(root / args.config)
    store = DataStore.from_config(cfg, root=root)
    cases_dir = Path(args.cases) if args.cases else root / cfg.get("cases_dir", "cases/")
    cases = load_cases(cases_dir)
    if args.case_id:
        cases = [c for c in cases if c.case_id == args.case_id]
        if not cases:
            print(f"No case {args.case_id}")
            return 1

    service_config, system_prompt = build_service_config(cfg, root, store)

    if args.mock_script:
        script = json.loads(Path(args.mock_script).read_text(encoding="utf-8"))
        client: ModelClient = MockModelClient(script)
    else:
        client = AnthropicModelClient(
            model=service_config.model,
            temperature=service_config.temperature,
            max_tokens=service_config.max_tokens,
        )

    runs_dir = root / cfg.get("runs_dir", "runs/")
    saved = 0
    for case in cases:
        for repeat_idx in range(1, args.n_runs + 1):
            if args.mock_script:
                client = MockModelClient(
                    json.loads(Path(args.mock_script).read_text(encoding="utf-8"))
                )
            trace = run_assistant(
                case, store, service_config, client, system_prompt, args.batch,
                repeat_idx=repeat_idx,
            )
            path = save_trace(trace, runs_dir)
            print(
                f"saved {path} case={case.case_id} #{repeat_idx} "
                f"termination={trace.termination}"
            )
            saved += 1

    print(f"Done: {saved} traces in runs/{args.batch}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
