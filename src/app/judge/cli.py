"""판정용 LLM 실행기.

  PYTHONPATH=src python -m app.judge.cli bundle    --run 7b80fcd3              # 판정 자료 묶음 확인
  PYTHONPATH=src python -m app.judge.cli judge     --run 7b80fcd3 2704322a     # 항목 판정 + 기준 검토
  PYTHONPATH=src python -m app.judge.cli judge     --labeled                   # 사람이 같은 기준으로 판정한 실행 전부
  PYTHONPATH=src python -m app.judge.cli judge     --run 7b80fcd3 --no-review  # 항목 판정만
  PYTHONPATH=src python -m app.judge.cli review    --run 7b80fcd3              # 이미 판정한 실행에 기준 검토만
  PYTHONPATH=src python -m app.judge.cli compare                               # 사람과 비교
  PYTHONPATH=src python -m app.judge.cli proposals                             # 기준 수정 제안 모아 보기
  PYTHONPATH=src python -m app.judge.cli decide    --id <제안 id> --approve --note "…"
  PYTHONPATH=src python -m app.judge.cli planted   --run 27b1e6a9              # 심은 실패 시험

  --dry-run: API를 부르지 않고 프롬프트 길이만 출력
모델: 환경 변수 OPENAI_JUDGE_MODEL 또는 config.yaml의 gpt_judge.model
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from app.config import load_config
from app.criteria.loader import load_criteria
from app.integrations.data.store import DataStore
from app.judge import compare as cmp
from app.judge import gpt_judge, prompts
from app.judge import proposals as props
from app.judge.bundle import build_bundle
from app.judge.planted import make_planted
from app.schemas.trace import Trace

ROOT = Path.cwd()
JUDGE_DIR = ROOT / "labels" / "judge"
JUDGMENTS = JUDGE_DIR / "gpt_judgments.jsonl"
REVIEWS = JUDGE_DIR / "gpt_reviews.jsonl"
DECISIONS = JUDGE_DIR / "proposal_decisions.jsonl"
HUMAN = ROOT / "labels" / "review_labels_v3.jsonl"


def settings(cfg: dict[str, Any]) -> tuple[str, str]:
    g = cfg.get("gpt_judge") or {}
    model = os.environ.get("OPENAI_JUDGE_MODEL") or g.get("model") or "gpt-4.1"
    return model, g.get("criteria_version") or "v3.2"


def find_run(cfg: dict[str, Any], run_id: str) -> Path:
    hits = sorted((ROOT / cfg.get("runs_dir", "runs/")).rglob(f"{run_id}*.json"))
    if not hits:
        raise SystemExit(f"실행 기록을 찾지 못함: {run_id}")
    return hits[0]


def load_trace(path: Path) -> Trace:
    return Trace.model_validate(json.loads(path.read_text(encoding="utf-8")))


def for_judge(bundle: dict[str, Any]) -> dict[str, Any]:
    """판정자에게 보내기 전에 답이 될 수 있는 정보(심은 실패의 기대값 등)를 뺀다."""
    return {k: v for k, v in bundle.items() if not k.startswith("_")}


def save_result(name: str, version: str, data: Any) -> Path:
    out = ROOT / "results" / "judge" / f"{name}_{version}_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def main() -> None:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["bundle", "judge", "review", "compare", "proposals", "decide", "planted"])
    ap.add_argument("--run", nargs="*", default=[])
    ap.add_argument("--labeled", action="store_true", help="사람이 같은 기준 버전으로 판정한 실행 전부")
    ap.add_argument("--annotator", default="A")
    ap.add_argument("--no-review", action="store_true")
    ap.add_argument("--id")
    ap.add_argument("--approve", action="store_true")
    ap.add_argument("--reject", action="store_true")
    ap.add_argument("--note", default="")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cfg = load_config(ROOT / "config.yaml")
    model, version = settings(cfg)
    criteria = load_criteria(version)
    humans = cmp.human_labels(HUMAN, version, args.annotator)

    if args.cmd == "proposals":
        rows = props.all_proposals(REVIEWS, DECISIONS, version)
        print(json.dumps(props.summary(rows), ensure_ascii=False, indent=1))
        for p in rows:
            print(f"\n[{p['status']}] {p['proposal_id']} · {props.TYPE_KO.get(p['type'], p['type'])} · {', '.join(p['target'])}")
            if p["before"]:
                print(f"  전: {p['before']}")
            print(f"  후: {p['after']}\n  계기: {p['trigger']}\n  이유: {p['reason']}")
        return

    if args.cmd == "decide":
        if not args.id or args.approve == args.reject:
            raise SystemExit("--id와 --approve 또는 --reject 중 하나가 필요합니다")
        props.decide(DECISIONS, args.id, "approved" if args.approve else "rejected", args.note)
        print("기록했습니다. 승인한 제안은 기준 문서에 직접 옮기고 버전을 올리세요.")
        return

    if args.cmd == "compare":
        res = cmp.compare(humans, cmp.judge_labels(JUDGMENTS, version, model), criteria)
        out = save_result("compare", version, res)
        print(json.dumps({k: v for k, v in res.items() if k != "disagreements"}, ensure_ascii=False, indent=1))
        print(f"엇갈림 {len(res['disagreements'])}건 → {out.relative_to(ROOT)}")
        return

    store = DataStore.from_config(cfg, root=ROOT)
    run_ids = list(args.run) + (list(humans) if args.labeled else [])

    def bundle_of(rid: str) -> tuple[Trace, dict[str, Any]]:
        t = load_trace(find_run(cfg, rid))
        return t, build_bundle(store, t)

    if args.cmd == "bundle":
        for rid in run_ids:
            print(json.dumps(bundle_of(rid)[1], ensure_ascii=False, indent=1))
        return

    if args.dry_run:
        for rid in run_ids:
            b = for_judge(bundle_of(rid)[1])
            sizes = [len(prompts.grader_prompt(criteria, sid, b)) for sid, *_ in criteria.stages]
            print(rid, f"항목 판정 {len(sizes)}회 · 회당 약 {max(sizes)}자 · 기준 검토 1회 {len(prompts.review_prompt(criteria, b, [], None))}자 이상")
        return

    client = gpt_judge.OpenAIClient(model)

    if args.cmd == "judge":
        for rid in run_ids:
            trace, b = bundle_of(rid)
            row = gpt_judge.judge_one(client, model, criteria, for_judge(b), JUDGMENTS,
                                      review_path=None if args.no_review else REVIEWS,
                                      human=humans.get(trace.run_id))
            o = row["output"]
            issues = [s["stage_id"] for s in o["stages"] if s["issue"]["type"] != "none"]
            print(rid[:8], o["final"], o.get("failed_stages", o["first_cause"]), "· 애매:", issues or "-", row["usage"])
        return

    if args.cmd == "review":
        judged = cmp.judge_labels(JUDGMENTS, version, model)
        for rid in run_ids:
            trace, b = bundle_of(rid)
            jr = judged.get(trace.run_id)
            if not jr or jr.get("method") != "healthbench_per_item":
                print(rid[:8], "항목 판정(새 방식)이 없어 건너뜀")
                continue
            r = gpt_judge.review_one(client, model, criteria, for_judge(b), jr, humans.get(trace.run_id), REVIEWS)
            print(rid[:8], f"제안 {len(r['proposals'])}개", r["no_change_reason"][:60])
        return

    if args.cmd == "planted":
        report = []
        for rid in run_ids:
            for b in make_planted(bundle_of(rid)[1]):
                meta = b["_planted"]
                row = gpt_judge.judge_one(client, model, criteria, for_judge(b), JUDGMENTS,
                                          tag=f"planted:{meta['name']}")
                got = row["output"].get("failed_stages") or ([row["output"]["first_cause"]] if row["output"].get("first_cause") else [])
                expected = meta["expected_first_cause"]
                caught = (not got) if expected is None else (expected in got)
                report.append({"run_id": rid, **meta, "judge_failed_stages": got, "caught": caught})
                print(rid[:8], meta["name"], "기대", meta["expected_first_cause"], "판정", got)
        print(f"맞힘 {sum(r['caught'] for r in report)}/{len(report)}")
        save_result("planted", version, report)


if __name__ == "__main__":
    main()
