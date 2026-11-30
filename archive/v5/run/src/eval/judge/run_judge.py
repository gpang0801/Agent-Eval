"""LLM-as-a-Judge runner — blocked until rubric/golden_set gates are open."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from eval.config import load_config, repo_root


def assert_judge_allowed(cfg: dict) -> None:
    if not cfg.get("judge", {}).get("enabled", False):
        raise SystemExit(
            "Judge blocked: judge.enabled=false (Human-first phase). "
            "Freeze rubric + golden set before enabling."
        )
    if not cfg.get("rubric", {}).get("frozen", False):
        raise SystemExit("Judge blocked: rubric.frozen=false")
    if not cfg.get("golden_set", {}).get("ready", False):
        raise SystemExit("Judge blocked: golden_set.ready=false")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run LLM judge (gated)")
    parser.add_argument("--batch", required=True)
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args(argv)

    root = repo_root()
    cfg = load_config(root / args.config)
    assert_judge_allowed(cfg)

    # Placeholder: full judge prompts/implementation come after Golden Set freeze (§7).
    print(
        "Judge gate open, but prompt templates are intentionally empty until "
        "Human Golden Labels exist. Implement prompts under src/eval/judge/prompts/."
    )
    out = root / cfg.get("results_dir", "results/") / args.batch
    out.mkdir(parents=True, exist_ok=True)
    (out / "judge.jsonl").write_text("", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
