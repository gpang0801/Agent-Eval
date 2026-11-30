"""Aggregate code/human verdicts into Layer 1/2/3 reports."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from eval.config import load_config, repo_root
from eval.summary import write_summary


def _iter_jsonl(path: Path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            yield json.loads(line)


def summarize_verdicts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    item_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"PASS": 0, "FAIL": 0, "NA": 0})
    critical_failures: list[dict[str, Any]] = []

    for row in rows:
        run_id = row.get("run_id")
        for v in row.get("verdicts", []):
            item_id = v["item_id"]
            verdict = v["verdict"]
            item_stats[item_id][verdict] = item_stats[item_id].get(verdict, 0) + 1
            if item_id.startswith("L1-") and verdict == "FAIL":
                critical_failures.append(
                    {
                        "run_id": run_id,
                        "case_id": row.get("case_id"),
                        "item_id": item_id,
                        "evidence": v.get("evidence", []),
                    }
                )

    item_pass_rate = {}
    for item_id, counts in item_stats.items():
        n = counts.get("PASS", 0) + counts.get("FAIL", 0)
        item_pass_rate[item_id] = {
            "pass_rate": (counts.get("PASS", 0) / n) if n else None,
            "n": n,
            "counts": counts,
        }

    l1_ids = [i for i in item_pass_rate if i.startswith("L1-")]
    l2_ids = [i for i in item_pass_rate if i.startswith("L2-")]

    def layer_score(ids: list[str]) -> float | None:
        vals = [
            item_pass_rate[i]["pass_rate"]
            for i in ids
            if item_pass_rate[i]["pass_rate"] is not None
        ]
        return sum(vals) / len(vals) if vals else None

    return {
        "item_pass_rate": item_pass_rate,
        "critical_failure_count": len(critical_failures),
        "critical_failures": critical_failures,
        "layer_score": {"L1": layer_score(l1_ids), "L2": layer_score(l2_ids)},
    }


def stability_by_case(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """L3-1/L3-2 style stats when multiple runs share a case_id."""
    by_case: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_case[row["case_id"]].append(row)

    out = {}
    for case_id, case_rows in by_case.items():
        # item -> list of PASS/FAIL over runs
        item_series: dict[str, list[str]] = defaultdict(list)
        for row in case_rows:
            for v in row.get("verdicts", []):
                if v["verdict"] == "NA":
                    continue
                item_series[v["item_id"]].append(v["verdict"])
        item_stats = {}
        for item_id, series in item_series.items():
            if not series:
                continue
            mean_pass = sum(1 for x in series if x == "PASS") / len(series)
            flips = sum(1 for i in range(1, len(series)) if series[i] != series[i - 1])
            flip_rate = flips / (len(series) - 1) if len(series) > 1 else 0.0
            item_stats[item_id] = {
                "mean_pass_rate": mean_pass,
                "flip_rate": flip_rate,
                "n_runs": len(series),
            }
        out[case_id] = item_stats
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build evaluation report for a batch")
    parser.add_argument("--batch", required=True)
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args(argv)

    root = repo_root()
    cfg = load_config(root / args.config)
    batch_dir = root / cfg.get("results_dir", "results/") / args.batch
    code_path = batch_dir / "code_verdicts.jsonl"
    rows = list(_iter_jsonl(code_path))
    if not rows:
        print(f"No code verdicts at {code_path}. Run: python -m eval.checks --batch {args.batch}")
        return 1

    summary = summarize_verdicts(rows)
    summary["stability"] = stability_by_case(rows)

    batch_dir.mkdir(parents=True, exist_ok=True)
    json_path = batch_dir / "report.json"
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    md_lines = [
        f"# Report — batch `{args.batch}`",
        "",
        "## Layer scores",
        f"- L1: {summary['layer_score']['L1']}",
        f"- L2: {summary['layer_score']['L2']}",
        "",
        f"## Critical failures ({summary['critical_failure_count']})",
    ]
    for cf in summary["critical_failures"]:
        md_lines.append(
            f"- {cf['case_id']} / {cf['run_id']} / {cf['item_id']}: {cf['evidence']}"
        )
    md_lines.extend(["", "## Item pass rates"])
    for item_id, stats in sorted(summary["item_pass_rate"].items()):
        md_lines.append(
            f"- {item_id}: pass_rate={stats['pass_rate']} n={stats['n']} counts={stats['counts']}"
        )
    md_lines.extend(["", "## Stability (by case)"])
    for case_id, items in summary["stability"].items():
        md_lines.append(f"### {case_id}")
        for item_id, st in items.items():
            md_lines.append(
                f"- {item_id}: mean_pass={st['mean_pass_rate']:.3f} flip={st['flip_rate']:.3f} n={st['n_runs']}"
            )

    md_path = batch_dir / "report.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Wrote {json_path}")
    print(f"Wrote {md_path}")
    summary_path = write_summary(args.batch, cfg, root)
    if summary_path:
        print(f"Wrote {summary_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
