"""Human Critique / label export and import (Blind annotation)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from eval.config import load_config, repo_root
from eval.schemas import HumanLabel, Trace


RUBRIC_ITEMS = [
    "L1-1",
    "L1-2",
    "L1-3",
    "L1-4",
    "L1-5",
    "L2-R1",
    "L2-R2",
    "L2-R5",
    "L2-C1",
    "L2-C2",
    "L2-C3",
    "L2-C4",
]


def _blind_markdown(trace: Trace, store_summary: str) -> str:
    """Export only Blind-visible fields (no purpose / notes / applicable_items / code verdicts)."""
    steps = []
    for s in trace.steps:
        steps.append(
            f"- step {s.idx}: `{s.tool}` args={json.dumps(s.arguments, ensure_ascii=False)} "
            f"error={s.error}"
        )
    final = trace.final.model_dump() if trace.final else None
    return f"""# Blind Annotation — run `{trace.run_id}`

## Case ID
{trace.case_id}

## Query / Session fields present in Trace
(Service config model={trace.service_config.model}, prompt={trace.service_config.prompt_version})

## Accessible Context / Data (summary)
{store_summary}

## Tool Trace
{chr(10).join(steps) or '(no tool steps)'}

## Final Response
```json
{json.dumps(final, ensure_ascii=False, indent=2)}
```

## Rubric (mark PASS / FAIL / NA + critique for each)
{chr(10).join(f'- {item}:' for item in RUBRIC_ITEMS)}

> Do not invent labels for hidden designer notes. If an item does not apply, use NA.
"""


def export_batch(
    *,
    batch: str,
    annotator: str,
    sample: int | None,
    root: Path,
    cfg: dict,
) -> None:
    runs_dir = root / cfg.get("runs_dir", "runs/") / batch
    labels_dir = root / cfg.get("labels_dir", "labels/")
    labels_dir.mkdir(parents=True, exist_ok=True)
    export_dir = labels_dir / f"export_{batch}_{annotator}"
    export_dir.mkdir(parents=True, exist_ok=True)

    traces = sorted(runs_dir.glob("*.json"))
    if sample is not None:
        traces = traces[:sample]

    template_path = labels_dir / f"{annotator}.jsonl"
    with template_path.open("w", encoding="utf-8") as tf:
        for path in traces:
            trace = Trace.model_validate(json.loads(path.read_text(encoding="utf-8")))
            md = _blind_markdown(
                trace,
                store_summary="Use Tool Trace results only; raw designer notes are hidden.",
            )
            (export_dir / f"{trace.run_id}.md").write_text(md, encoding="utf-8")
            blank = {
                "annotator": annotator,
                "run_id": trace.run_id,
                "case_id": trace.case_id,
                "items": {
                    item: {"verdict": "NA", "critique": ""} for item in RUBRIC_ITEMS
                },
                "primary_stage": None,
                "note": "",
            }
            tf.write(json.dumps(blank, ensure_ascii=False) + "\n")

    print(f"Exported {len(traces)} markdown files -> {export_dir}")
    print(f"Empty label template -> {template_path}")


def import_labels(path: Path) -> tuple[int, list[str]]:
    warnings: list[str] = []
    n = 0
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        label = HumanLabel.model_validate(json.loads(line))
        for item_id, item in label.items.items():
            if item.verdict in {"PASS", "FAIL"} and not (item.critique or "").strip():
                warnings.append(
                    f"{path.name}:{line_no} {label.run_id} {item_id}: empty critique"
                )
        rows.append(label)
        n += 1

    # rewrite normalized
    out = path
    with out.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row.model_dump(), ensure_ascii=False) + "\n")
    return n, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Human label export/import")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_export = sub.add_parser("export")
    p_export.add_argument("--batch", required=True)
    p_export.add_argument("--annotator", required=True)
    p_export.add_argument("--sample", type=int, default=None)
    p_export.add_argument("--config", default="config.yaml")

    p_import = sub.add_parser("import")
    p_import.add_argument("--file", required=True)

    args = parser.parse_args(argv)
    root = repo_root()

    if args.cmd == "export":
        cfg = load_config(root / args.config)
        export_batch(
            batch=args.batch,
            annotator=args.annotator,
            sample=args.sample,
            root=root,
            cfg=cfg,
        )
        return 0

    if args.cmd == "import":
        n, warnings = import_labels(Path(args.file))
        print(f"Imported/normalized {n} labels from {args.file}")
        for w in warnings:
            print(f"WARN: {w}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
