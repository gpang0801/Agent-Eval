"""Human-Human and Human-Judge agreement metrics."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from eval.schemas import HumanLabel


def load_labels(path: Path) -> dict[str, HumanLabel]:
    out: dict[str, HumanLabel] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        lab = HumanLabel.model_validate(json.loads(line))
        out[lab.run_id] = lab
    return out


def _cohen_kappa(pairs: list[tuple[str, str]]) -> float | None:
    if not pairs:
        return None
    labels = sorted({x for ab in pairs for x in ab})
    if len(labels) < 2:
        # degenerate
        agree = sum(1 for a, b in pairs if a == b) / len(pairs)
        return agree
    n = len(pairs)
    matrix = {(i, j): 0 for i in labels for j in labels}
    for a, b in pairs:
        matrix[(a, b)] += 1
    po = sum(matrix[(i, i)] for i in labels) / n
    pa = Counter(a for a, _ in pairs)
    pb = Counter(b for _, b in pairs)
    pe = sum((pa[i] / n) * (pb[i] / n) for i in labels)
    if pe == 1:
        return 1.0
    return (po - pe) / (1 - pe)


def agreement_report(
    a: dict[str, HumanLabel],
    b: dict[str, HumanLabel],
) -> dict:
    shared = sorted(set(a) & set(b))
    per_item: dict[str, dict] = {}
    all_pairs: list[tuple[str, str]] = []

    item_ids = sorted({i for lab in list(a.values()) + list(b.values()) for i in lab.items})
    for item_id in item_ids:
        pairs: list[tuple[str, str]] = []
        for run_id in shared:
            va = a[run_id].items.get(item_id)
            vb = b[run_id].items.get(item_id)
            if not va or not vb:
                continue
            if va.verdict == "NA" or vb.verdict == "NA":
                continue
            pairs.append((va.verdict, vb.verdict))
        if not pairs:
            continue
        raw = sum(1 for x, y in pairs if x == y) / len(pairs)
        kappa = _cohen_kappa(pairs)
        dist = Counter(x for pair in pairs for x in pair)
        per_item[item_id] = {
            "raw_agreement": raw,
            "cohen_kappa": kappa,
            "n": len(pairs),
            "class_counts": dict(dist),
        }
        all_pairs.extend(pairs)

    overall = None
    if all_pairs:
        overall = {
            "raw_agreement": sum(1 for x, y in all_pairs if x == y) / len(all_pairs),
            "cohen_kappa": _cohen_kappa(all_pairs),
            "n": len(all_pairs),
        }

    disagreements = []
    for run_id in shared:
        for item_id in item_ids:
            va = a[run_id].items.get(item_id)
            vb = b[run_id].items.get(item_id)
            if not va or not vb:
                continue
            if va.verdict == "NA" or vb.verdict == "NA":
                continue
            if va.verdict != vb.verdict:
                disagreements.append(
                    {
                        "run_id": run_id,
                        "case_id": a[run_id].case_id,
                        "item_id": item_id,
                        "a": va.model_dump(),
                        "b": vb.model_dump(),
                    }
                )

    return {
        "shared_runs": len(shared),
        "overall": overall,
        "per_item": per_item,
        "disagreements": disagreements,
    }


def write_disagreements_md(path: Path, report: dict) -> None:
    lines = ["# Disagreements", ""]
    for d in report.get("disagreements", []):
        lines.append(f"## {d['case_id']} / {d['run_id']} / {d['item_id']}")
        lines.append(f"- A: {d['a']['verdict']} — {d['a']['critique']}")
        lines.append(f"- B: {d['b']['verdict']} — {d['b']['critique']}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compute label agreement")
    parser.add_argument("--a", help="Human label file A")
    parser.add_argument("--b", help="Human label file B")
    parser.add_argument("--golden", help="Golden labels")
    parser.add_argument("--judge", help="Judge labels jsonl")
    parser.add_argument("--out", default="results/disagreements.md")
    args = parser.parse_args(argv)

    if args.golden and args.judge:
        # judge file format: {run_id, case_id, items: {id: {verdict, critique}}}
        golden = load_labels(Path(args.golden))
        judge_raw = {}
        for line in Path(args.judge).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            judge_raw[row["run_id"]] = HumanLabel(
                annotator="judge",
                run_id=row["run_id"],
                case_id=row["case_id"],
                items=row["items"],
            )
        report = agreement_report(golden, judge_raw)
    elif args.a and args.b:
        report = agreement_report(load_labels(Path(args.a)), load_labels(Path(args.b)))
    else:
        print("Provide --a/--b or --golden/--judge")
        return 1

    print(json.dumps({k: v for k, v in report.items() if k != "disagreements"}, indent=2))
    print(f"disagreements={len(report['disagreements'])}")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_disagreements_md(out, report)
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
