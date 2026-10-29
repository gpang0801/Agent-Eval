"""Per-case batch summary: pass rates, stability, termination, tool-call health.

Works on both old (`obs-v1`) and new Traces. Fields added after `obs-v1`
(`termination`, `result_count`, `usage`, `duration_ms`) are derived from
steps/final when missing, or left out of the averages.

k-run stability (`pass_all_k`) only means something across repeats of the same
case, so the batch-level value is the mean of per-case values, never the pooled
pass rate raised to k.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any

from eval.config import load_config, repo_root
from eval.data_store import DataStore
from eval.schemas import Trace

PASS_ALL_K = (3, 5)
NO_RECS = "(none)"
CONSENSUS = "consensus"


def _iter_jsonl(path: Path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            yield json.loads(line)


def load_traces(batch_dir: Path) -> list[Trace]:
    return [
        Trace.model_validate(json.loads(p.read_text(encoding="utf-8")))
        for p in sorted(batch_dir.glob("*.json"))
    ]


def termination_of(trace: Trace) -> str:
    if trace.termination:
        return trace.termination
    if trace.error:
        return "max_steps" if trace.error == "MAX_STEPS" else "error"
    if trace.final is not None:
        if trace.steps and trace.steps[-1].tool == "final_answer":
            return "final_answer"
        return "no_tool_call"
    return "error"


def result_count_of(step) -> int | None:
    if step.result_count is not None:
        return step.result_count
    result = step.result
    if not isinstance(result, dict):
        return None
    for key in ("products", "reviews", "interactions"):
        if isinstance(result.get(key), list):
            return len(result[key])
    return None


def bad_argument(step, categories: set[str], subcategories: set[str]) -> bool:
    """ARGUMENT_ERROR, or a search_products enum filter outside the allowed values."""
    if step.error == "ARGUMENT_ERROR":
        return True
    if step.tool == "search_products":
        cat = step.arguments.get("category")
        sub = step.arguments.get("subcategory")
        if cat is not None and cat not in categories:
            return True
        if sub is not None and sub not in subcategories:
            return True
    return False


def rec_set_key(trace: Trace) -> str:
    if not trace.final or not trace.final.recommendations:
        return NO_RECS
    return ",".join(sorted({r.product_id for r in trace.final.recommendations}))


def overall_from_verdicts(verdicts: list[dict[str, Any]]) -> str | None:
    """PASS unless any item FAILs; None when every item is NA."""
    vals = [v["verdict"] for v in verdicts if v["verdict"] != "NA"]
    if not vals:
        return None
    return "FAIL" if "FAIL" in vals else "PASS"


def _mean(vals: list[float]) -> float | None:
    return sum(vals) / len(vals) if vals else None


def case_pass_stats(outcomes: list[str]) -> dict[str, Any]:
    """Pass stats over repeated runs of one case."""
    rate = outcomes.count("PASS") / len(outcomes) if outcomes else None
    return {
        "pass_rate": rate,
        "n_judged": len(outcomes),
        "pass_all_k": {str(k): (rate**k if rate is not None else None) for k in PASS_ALL_K},
        "all_runs_passed": bool(outcomes) and all(o == "PASS" for o in outcomes),
        "flip": "PASS" in outcomes and "FAIL" in outcomes,
    }


def batch_pass_stats(case_stats: list[dict[str, Any]]) -> dict[str, Any]:
    """Batch view built from per-case stats (cases with no judged runs are skipped)."""
    judged = [s for s in case_stats if s["n_judged"]]
    n_pass = sum(s["pass_rate"] * s["n_judged"] for s in judged)
    n_judged = sum(s["n_judged"] for s in judged)
    return {
        "pass_rate": (n_pass / n_judged) if n_judged else None,
        "n_judged": n_judged,
        "n_cases": len(judged),
        "pass_all_k": {
            str(k): _mean([s["pass_all_k"][str(k)] for s in judged]) for k in PASS_ALL_K
        },
        "all_runs_passed_cases": sum(1 for s in judged if s["all_runs_passed"]),
        "flip_cases": sum(1 for s in judged if s["flip"]),
    }


def l2_by_run(label_rows: list[dict[str, Any]], run_ids: set[str]) -> dict[str, dict[str, str]]:
    """run_id -> annotator -> overall verdict. A later row from the same annotator wins."""
    out: dict[str, dict[str, str]] = defaultdict(dict)
    for row in label_rows:
        run_id = row.get("run_id")
        if run_id not in run_ids:
            continue
        items = [{"verdict": v["verdict"]} for v in (row.get("items") or {}).values()]
        if (o := overall_from_verdicts(items)) is not None:
            out[run_id][row.get("annotator") or "unknown"] = o
    return out


def _agreement(per_run: list[dict[str, str]]) -> dict[str, Any]:
    """Raw agreement on the overall verdict, over every annotator pair on the same run."""
    n_pairs = n_agree = 0
    for by_ann in per_run:
        verdicts = [v for a, v in sorted(by_ann.items()) if a != CONSENSUS]
        for a, b in combinations(verdicts, 2):
            n_pairs += 1
            n_agree += a == b
    return {
        "n_pairs": n_pairs,
        "n_agree": n_agree,
        "raw_agreement": (n_agree / n_pairs) if n_pairs else None,
    }


def summarize_l2(traces: list[Trace], l2: dict[str, dict[str, str]]) -> dict[str, Any] | None:
    per_run = [l2[t.run_id] for t in traces if t.run_id in l2]
    if not per_run:
        return None
    annotators = sorted({a for by_ann in per_run for a in by_ann} - {CONSENSUS})
    out: dict[str, Any] = {
        "by_annotator": {
            a: case_pass_stats([by_ann[a] for by_ann in per_run if a in by_ann])
            for a in annotators
        },
        "agreement": _agreement(per_run),
    }
    consensus = [by_ann[CONSENSUS] for by_ann in per_run if CONSENSUS in by_ann]
    if consensus:
        out["consensus"] = case_pass_stats(consensus)
    return out


def _batch_l2(case_l2: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not case_l2:
        return None
    annotators = sorted({a for c in case_l2 for a in c["by_annotator"]})
    n_pairs = sum(c["agreement"]["n_pairs"] for c in case_l2)
    n_agree = sum(c["agreement"]["n_agree"] for c in case_l2)
    out: dict[str, Any] = {
        "by_annotator": {
            a: batch_pass_stats([c["by_annotator"][a] for c in case_l2 if a in c["by_annotator"]])
            for a in annotators
        },
        "agreement": {
            "n_pairs": n_pairs,
            "n_agree": n_agree,
            "raw_agreement": (n_agree / n_pairs) if n_pairs else None,
        },
    }
    consensus = [c["consensus"] for c in case_l2 if "consensus" in c]
    if consensus:
        out["consensus"] = batch_pass_stats(consensus)
    return out


def tool_stats(traces: list[Trace], categories: set[str], subcategories: set[str]) -> dict[str, Any]:
    n_search = n_zero = n_search_bad = n_calls = n_bad = 0
    for t in traces:
        for s in t.steps:
            if s.tool == "final_answer":
                continue
            n_calls += 1
            bad = bad_argument(s, categories, subcategories)
            n_bad += bad
            if s.tool == "search_products":
                n_search += 1
                n_search_bad += bad
                if result_count_of(s) == 0:
                    n_zero += 1

    usage_keys = sorted({k for t in traces for k in t.usage})
    durations = [t.duration_ms for t in traces if t.duration_ms is not None]
    return {
        "termination": dict(Counter(termination_of(t) for t in traces)),
        "avg_steps": _mean([len(t.steps) for t in traces]),
        "search_calls": n_search,
        "zero_result_searches": n_zero,
        "zero_result_search_rate": (n_zero / n_search) if n_search else None,
        "search_bad_argument_calls": n_search_bad,
        "search_bad_argument_rate": (n_search_bad / n_search) if n_search else None,
        "all_calls": n_calls,
        "all_calls_bad_argument_calls": n_bad,
        "all_calls_bad_argument_rate": (n_bad / n_calls) if n_calls else None,
        "usage_avg": {
            k: _mean([t.usage[k] for t in traces if k in t.usage]) for k in usage_keys
        },
        "duration_ms_avg": _mean(durations),
    }


def build_summary(
    traces: list[Trace],
    code_rows: list[dict[str, Any]],
    label_rows: list[dict[str, Any]],
    store: DataStore,
) -> dict[str, Any]:
    l1_overall = {r["run_id"]: overall_from_verdicts(r.get("verdicts", [])) for r in code_rows}
    l2 = l2_by_run(label_rows, {t.run_id for t in traces})
    categories = set(store.categories())
    subcategories = set(store.subcategories())

    by_case: dict[str, list[Trace]] = defaultdict(list)
    for t in traces:
        by_case[t.case_id].append(t)

    cases: dict[str, dict[str, Any]] = {}
    for case_id, ts in sorted(by_case.items()):
        case: dict[str, Any] = {
            "n_runs": len(ts),
            "l1": case_pass_stats([o for t in ts if (o := l1_overall.get(t.run_id))]),
        }
        if (case_l2 := summarize_l2(ts, l2)) is not None:
            case["l2"] = case_l2
        case["rec_sets"] = dict(Counter(rec_set_key(t) for t in ts).most_common())
        case.update(tool_stats(ts, categories, subcategories))
        cases[case_id] = case

    overall: dict[str, Any] = {
        "n_runs": len(traces),
        "l1": batch_pass_stats([c["l1"] for c in cases.values()]),
    }
    if (batch_l2 := _batch_l2([c["l2"] for c in cases.values() if "l2" in c])) is not None:
        overall["l2"] = batch_l2
    overall.update(tool_stats(traces, categories, subcategories))
    return {"n_runs": len(traces), "overall": overall, "cases": cases}


def write_summary(
    batch: str,
    cfg: dict[str, Any],
    root: Path,
    verdicts_file: str = "code_verdicts.jsonl",
    out_file: str = "summary.json",
) -> Path | None:
    runs_dir = root / cfg.get("runs_dir", "runs/") / batch
    if not runs_dir.exists():
        print(f"Missing batch dir: {runs_dir}")
        return None
    results_dir = root / cfg.get("results_dir", "results/") / batch
    labels_dir = root / cfg.get("labels_dir", "labels/")

    code_rows = list(_iter_jsonl(results_dir / verdicts_file))
    label_rows = [row for p in sorted(labels_dir.glob("*.jsonl")) for row in _iter_jsonl(p)]
    store = DataStore.from_config(cfg, root=root)
    summary = build_summary(load_traces(runs_dir), code_rows, label_rows, store)
    summary["batch"] = batch
    summary["verdicts_file"] = verdicts_file

    results_dir.mkdir(parents=True, exist_ok=True)
    out = results_dir / out_file
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Per-case summary for a run batch")
    parser.add_argument("--batch", required=True)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument(
        "--verdicts",
        default="code_verdicts.jsonl",
        help="L1 verdict file under results/<batch>/ (e.g. code_verdicts_t2.jsonl)",
    )
    parser.add_argument("--out", default="summary.json", help="output file under results/<batch>/")
    args = parser.parse_args(argv)

    root = repo_root()
    cfg = load_config(root / args.config)
    out = write_summary(args.batch, cfg, root, verdicts_file=args.verdicts, out_file=args.out)
    if out is None:
        return 1
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
