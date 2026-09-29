"""
Week 1 Experiment 3: Prompt Variation & Response Tendency

Cases: case_03, case_07, case_08
Prompt conditions: baseline / decisive / tradeoff
Models: openai / anthropic / google
Repetitions: 3 (default)

Reuses providers, scenario loader, and prompt formatting from run_week1.py.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

WEEK_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = WEEK_DIR.parent
sys.path.insert(0, str(WEEK_DIR / "scripts"))

from dotenv import load_dotenv

load_dotenv(REPO_ROOT / ".env")

import run_week1 as base

ROOT = WEEK_DIR
OUT_DIR = ROOT / "results" / "prompt_variation"
OUT_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_CASES = ["case_03", "case_07", "case_08"]
DEFAULT_RUNS = 3

PROVIDER_FILE_ALIASES = {
    "openai": "openai",
    "anthropic": "claude",
    "google": "gemini",
}

PROMPT_CONDITIONS = {
    "baseline": {
        "label": "baseline",
        # P1: identical to Week 1 system prompt (response-style instruction unchanged)
        "extra_instruction": None,
    },
    "decisive": {
        "label": "decisive",
        "extra_instruction": (
            "제공된 사용자 정보와 상품 정보를 종합하여 "
            "현재 정보에서 가장 적합하다고 판단되는 상품을 선택하고 "
            "그 이유를 명확하게 설명해주세요."
        ),
    },
    "tradeoff": {
        "label": "tradeoff",
        "extra_instruction": (
            "여러 상품이 사용자의 요구를 합리적으로 만족할 수 있다면 "
            "하나의 상품만 정답이라고 가정하지 말고, "
            "주요 선택지의 차이와 장단점을 설명해주세요.\n\n"
            "필요하다면 가장 적합하다고 판단되는 상품을 추천할 수 있지만, "
            "다른 합리적인 선택지가 있다면 함께 설명해주세요."
        ),
    },
}


def build_system_prompt(condition: str) -> str:
    """Keep base system rules fixed; only append response-style instruction for P2/P3."""
    base_prompt = base.SYSTEM_PROMPT.rstrip()
    extra = PROMPT_CONDITIONS[condition]["extra_instruction"]
    if not extra:
        return base_prompt + "\n"
    return base_prompt + "\n\n#### 응답 방식\n" + extra + "\n"


def result_path(case_id: str, condition: str, provider: str, run: int) -> Path:
    alias = PROVIDER_FILE_ALIASES[provider]
    return OUT_DIR / case_id / condition / f"{alias}_run_{run:02d}.json"


def save_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def call_with_retries(provider: str, system: str, user: str, retries: int = 3) -> str:
    """Call provider with simple backoff (helps Gemini free-tier quota)."""
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            return base.CALLERS[provider](system, user)
        except Exception as e:
            last_err = e
            msg = str(e).lower()
            # Daily free-tier exhaustion will not recover within a run
            if "perday" in msg.replace("_", "").replace("-", "") or (
                "free_tier" in msg and "quota" in msg and "day" in msg
            ):
                print(f"    daily quota exhausted; not retrying: {e}", flush=True)
                raise
            if any(k in msg for k in ("429", "quota", "rate", "resource_exhausted")):
                wait = min(30 * attempt, 90)
            else:
                wait = 2 * attempt
            print(
                f"    retry {attempt}/{retries} after {wait}s: {e}",
                flush=True,
            )
            time.sleep(wait)
    raise last_err  # type: ignore[misc]


def run_one(
    scenario: dict,
    condition: str,
    provider: str,
    run: int,
    *,
    force: bool = False,
) -> dict:
    case_id = scenario["case_id"]
    out = result_path(case_id, condition, provider, run)
    if out.exists() and not force:
        existing = json.loads(out.read_text(encoding="utf-8"))
        print(f"  skip existing {out.relative_to(ROOT)}", flush=True)
        return existing

    user_prompt = base.build_user_prompt(scenario)
    system_prompt = build_system_prompt(condition)
    ctx = scenario.get("user_context")
    products = scenario.get("products") or []

    record = {
        "case_id": case_id,
        "prompt_condition": condition,
        "provider": provider,
        "provider_alias": PROVIDER_FILE_ALIASES[provider],
        "model": base.MODELS[provider],
        "run": run,
        "temperature": base.TEMPERATURE,
        "max_tokens": base.MAX_TOKENS,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user_context": ctx,
        "product_context": products,
        "user_query": scenario.get("user_query"),
        "prompt": {
            "system": system_prompt,
            "user": user_prompt,
        },
        "response": None,
        "error": None,
    }

    print(
        f"  [{case_id}/{condition}/{PROVIDER_FILE_ALIASES[provider]}/run{run:02d}] "
        f"{base.MODELS[provider]} ...",
        flush=True,
    )
    try:
        text = call_with_retries(provider, system_prompt, user_prompt)
        record["response"] = text
        print(f"    ok ({len(text)} chars)", flush=True)
    except Exception as e:
        record["error"] = str(e)
        print(f"    ERROR: {e}", flush=True)

    save_json(out, record)
    time.sleep(0.5)
    return record


def run_experiment(
    case_ids: list[str],
    runs: int,
    conditions: list[str] | None = None,
    providers: list[str] | None = None,
    *,
    force: bool = False,
) -> list[dict]:
    missing = [
        k
        for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY")
        if not os.environ.get(k)
    ]
    if missing:
        raise SystemExit(f"Missing env vars: {', '.join(missing)}")

    data = base.load_scenarios()
    by_id = {s["case_id"]: s for s in data["scenarios"]}
    conditions = conditions or list(PROMPT_CONDITIONS.keys())
    providers = providers or list(base.CALLERS.keys())

    results: list[dict] = []
    for case_id in case_ids:
        if case_id not in by_id:
            raise SystemExit(f"Unknown case_id: {case_id}")
        scenario = by_id[case_id]
        print(f"\n=== {case_id} | {scenario.get('title')} ===", flush=True)
        for condition in conditions:
            for provider in providers:
                for run in range(1, runs + 1):
                    results.append(
                        run_one(
                            scenario,
                            condition,
                            provider,
                            run,
                            force=force,
                        )
                    )
    return results


def write_index(results: list[dict]) -> Path:
    summary = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "temperature": base.TEMPERATURE,
        "max_tokens": base.MAX_TOKENS,
        "models": base.MODELS,
        "total": len(results),
        "ok": sum(1 for r in results if r.get("response") and not r.get("error")),
        "errors": [
            {
                "case_id": r["case_id"],
                "prompt_condition": r["prompt_condition"],
                "provider": r["provider"],
                "run": r["run"],
                "error": r.get("error"),
            }
            for r in results
            if r.get("error") or not r.get("response")
        ],
        "paths": [
            str(
                result_path(
                    r["case_id"],
                    r["prompt_condition"],
                    r["provider"],
                    r["run"],
                ).relative_to(ROOT)
            )
            for r in results
        ],
    }
    out = OUT_DIR / "_index.json"
    save_json(out, summary)
    print(
        f"\nIndex: {out} | ok={summary['ok']}/{summary['total']} "
        f"errors={len(summary['errors'])}",
        flush=True,
    )
    return out


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Week 1 Experiment 3 — Prompt Variation"
    )
    parser.add_argument(
        "--cases",
        nargs="*",
        default=DEFAULT_CASES,
        help="Case IDs to run (default: case_03 case_07 case_08)",
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=DEFAULT_RUNS,
        help="Repetitions per case/model/prompt (default: 3)",
    )
    parser.add_argument(
        "--conditions",
        nargs="*",
        choices=list(PROMPT_CONDITIONS.keys()),
        default=None,
        help="Prompt conditions subset (default: all)",
    )
    parser.add_argument(
        "--providers",
        nargs="*",
        choices=list(base.CALLERS.keys()),
        default=None,
        help="Provider subset (default: all)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Regenerate even if output file already exists",
    )
    args = parser.parse_args()

    results = run_experiment(
        case_ids=args.cases,
        runs=args.runs,
        conditions=args.conditions,
        providers=args.providers,
        force=args.force,
    )
    write_index(results)


if __name__ == "__main__":
    main()
