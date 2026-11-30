"""같은 질문 5회 묶음의 3층 안정성.

  python3 scripts/stability.py
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs" / "stability_x5"
JUDGMENTS = ROOT / "labels" / "judge" / "gpt_judgments.jsonl"
TRUTH = ROOT / "results" / "stability_x5" / "truth.jsonl"
CASES = ROOT / "cases" / "stability_x5" / "selected.jsonl"
SETTLED = ROOT / "results" / "batch100" / "settled_40.jsonl"
OUT = ROOT / "results" / "stability_x5"
L1 = ("L1-1", "L1-2", "L1-6")
STAGES = ("1-조건위반", "2-근거", "3-단정")
HAIKU_IN, HAIKU_OUT = 1.0, 5.0
GPT_IN, GPT_OUT = 2.0, 8.0

KINDS = {
    "B100-003": "통과 유지 확인",
    "B100-013": "통과 유지 확인",
    "B100-065": "근거 1건으로 단정, 허용 경계",
    "B100-016": "다른 종류 구매 이력을 같은 종류처럼 씀",
    "B100-027": "다른 종류 구매 이력을 같은 종류처럼 씀",
    "B100-006": "없는 구매 이력을 지어냄",
    "B100-017": "상품 조건 불일치(브랜드)",
    "B100-041": "근거를 옮긴 세부(숫자·요약) 오류",
    "B100-081": "범위 밖 리뷰어를 비슷한 체형이라 부름",
    "B100-046": "선물(착용자가 본인이 아님)",
}
REPEAT_CASES = ["B100-003", "B100-065", "B100-016", "B100-017", "B100-041"]


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def flipped(values: list[str]) -> bool:
    return len(set(values)) > 1


def dist(ns: list[int]) -> str:
    c = Counter(ns)
    return ", ".join(f"{k}회 {c[k]}건" for k in range(0, 6) if c[k])


def main() -> None:
    cases = {r["case_id"]: r for r in load_jsonl(CASES)}
    settled = {r["case_id"]: r for r in load_jsonl(SETTLED)}
    judgments = [r for r in load_jsonl(JUDGMENTS) if r.get("tag") == "stability_x5" and r.get("criteria_version") == "v3.7"]
    by_run = {r["run_id"]: r for r in judgments}
    truth = {r["run_id"]: r for r in load_jsonl(TRUTH)}
    groups: dict[str, list[dict]] = {}
    errors = 0
    tin = tout = 0
    for path in sorted(RUNS.glob("*.json")):
        trace = json.loads(path.read_text(encoding="utf-8"))
        usage = trace.get("usage") or {}
        if trace.get("error"):
            errors += 1
        else:
            groups.setdefault(trace.get("case_id"), []).append(trace)
        tin += int(usage.get("input_tokens") or 0)
        tout += int(usage.get("output_tokens") or 0)
    used_ids = {t["run_id"] for traces in groups.values() for t in traces}
    used_j = [r for r in judgments if r.get("run_id") in used_ids]
    j_in = sum(int((r.get("usage") or {}).get("input_tokens") or 0) for r in judgments)
    j_out = sum(int((r.get("usage") or {}).get("output_tokens") or 0) for r in judgments)

    cards = []
    for cid in KINDS:
        traces = groups.get(cid, [])
        reps = []
        for trace in traces:
            j = by_run.get(trace["run_id"], {})
            out = j.get("output") or {}
            recs = ((trace.get("final") or {}).get("recommendations") or [])
            rec = recs[0] if recs else {}
            stage_v = {s["stage_id"]: s["verdict"] for s in out.get("stages") or []}
            l1_fail = set(out.get("L1_failed") or [])
            reps.append({
                "run_id": trace["run_id"],
                "final": out.get("final"),
                "first_cause": out.get("first_cause"),
                "product_id": rec.get("product_id"),
                "size": rec.get("size"),
                "stages": stage_v,
                "l1": {k: ("FAIL" if k in l1_fail else "PASS") for k in L1},
                "truth": truth.get(trace["run_id"]),
            })
        finals = [r["final"] for r in reps if r["final"]]
        passes = sum(1 for v in finals if v == "PASS")
        products = {r["product_id"] for r in reps if r["product_id"]}
        sizes = {r["size"] for r in reps if r["size"]}
        truth_rows = [r["truth"] for r in reps if r["truth"] and "excluded" not in r["truth"]]
        excluded = [r["truth"]["excluded"] for r in reps if r["truth"] and "excluded" in r["truth"]]
        fit_n = sum(1 for t in truth_rows if t.get("rec_fits")) if truth_rows else None
        stage_flip = {}
        for sid in STAGES:
            vals = [r["stages"].get(sid) for r in reps if r["stages"].get(sid)]
            stage_flip[sid] = flipped(vals) if vals else False
        l1_flip = {}
        for k in L1:
            vals = [r["l1"][k] for r in reps if r["final"]]
            l1_flip[k] = flipped(vals) if vals else False
        want = settled[cid]["settled"]
        same = sum(1 for v in finals if v == want)
        cards.append({
            "case_id": cid,
            "kind": KINDS[cid],
            "query": cases[cid]["query"],
            "settled": want,
            "n": len(reps),
            "pass_count": passes,
            "all_pass": int(passes == 5 and len(finals) == 5),
            "flipped": int(flipped(finals)) if finals else 0,
            "stage_flip": stage_flip,
            "l1_flip": l1_flip,
            "truth_fit_count": fit_n,
            "truth_status": "해당 없음" if not truth_rows else ("모두 맞음" if fit_n == len(truth_rows) == 5 else ("모두 틀림" if fit_n == 0 else "일부 맞음")),
            "product_kinds": len(products),
            "size_kinds": len(sizes),
            "agree_settled": same,
            "runs": [{k: r[k] for k in ("run_id", "final", "first_cause", "product_id", "size")} for r in reps],
        })

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "stability.json").write_text(json.dumps({"cases": cards}, ensure_ascii=False, indent=2), encoding="utf-8")

    def block(rows: list[dict]) -> list[str]:
        return [
            f"- 전부 통과 {sum(r['all_pass'] for r in rows)}/{len(rows)}",
            f"- 판정 뒤집힘 {sum(r['flipped'] for r in rows)}/{len(rows)}",
            f"- 과정 안정성(5회 중 통과): {dist([r['pass_count'] for r in rows]) or '없음'}",
            f"- 맞춘 판정과 같은 횟수: {dist([r['agree_settled'] for r in rows]) or '없음'}",
        ]

    lines = [
        "# 안정성 5회",
        "",
        "유형마다 1~2건이라 비율로 일반화하지 않는다.",
        "",
        f"- 성공 실행 {sum(len(v) for v in groups.values())}건(질문 10 × 5) · 크레딧 오류로 제외한 기록 {errors}건 · 입력 토큰 {tin:,} · 출력 토큰 {tout:,} · 추정 비용 ${tin/1e6*HAIKU_IN + tout/1e6*HAIKU_OUT:.2f}",
        f"- 판정 {len(used_j)}건을 지표에 사용 · 크레딧 오류 기록 판정 {len(judgments) - len(used_j)}건 포함 · 입력 토큰 {j_in:,} · 출력 토큰 {j_out:,} · 추정 비용 ${j_in/1e6*GPT_IN + j_out/1e6*GPT_OUT:.2f}",
        "",
        "## 전체",
        *block(cards),
        "",
        "## 유형별",
    ]
    for kind in dict.fromkeys(KINDS.values()):
        rows = [r for r in cards if r["kind"] == kind]
        lines.append(f"### {kind}")
        lines.extend(block(rows))
        lines.append("")
    lines.append("## 단계별 뒤집힘")
    lines.append("")
    lines.append("| 항목 | 뒤집힌 케이스 |")
    lines.append("|---|---|")
    for k in L1:
        n = sum(1 for r in cards if r["l1_flip"].get(k))
        lines.append(f"| 1층 {k} | {n} |")
    for sid in STAGES:
        n = sum(1 for r in cards if r["stage_flip"].get(sid))
        lines.append(f"| 2층 {sid} | {n} |")
    comparable = [r for r in cards if r["truth_fit_count"] is not None]
    lines += [
        "",
        "## 결과 안정성",
        "",
        f"- 대조 가능 {len(comparable)}건",
        f"- 5회 모두 맞음 {sum(1 for r in comparable if r['truth_status']=='모두 맞음')}",
        f"- 일부 맞음 {sum(1 for r in comparable if r['truth_status']=='일부 맞음')}",
        f"- 모두 틀림 {sum(1 for r in comparable if r['truth_status']=='모두 틀림')}",
        "",
        "## 다양성",
        "",
        f"- 상품이 바뀐 케이스 {sum(1 for r in cards if r['product_kinds']>1)}",
        f"- 그중 5회 모두 통과 {sum(1 for r in cards if r['product_kinds']>1 and r['all_pass'])} (상품은 바뀌어도 기준은 지킨 사례)",
        "",
        "## 판정이 뒤집힌 케이스",
        "",
    ]
    flips = [r for r in cards if r["flipped"]]
    if not flips:
        lines.append("없음")
    for r in flips:
        changed = [k for k, v in {**{f"1층 {a}": b for a, b in r["l1_flip"].items()}, **{f"2층 {a}": b for a, b in r["stage_flip"].items()}}.items() if v]
        seq = " ".join(x["final"] or "-" for x in r["runs"])
        lines.append(f"- {r['case_id']} · {r['query']}")
        lines.append(f"  - 5회 최종: {seq}")
        lines.append(f"  - 뒤집힌 단계: {', '.join(changed) or '최종만'}")
    lines += [
        "",
        "3층은 GPT 판정 기준이며 사람 판정이 아니다. 판정이 뒤집힌 원인이 응답 변화인지 GPT 판정 흔들림인지는 이 숫자만으로 구분되지 않는다.",
        "",
    ]

    repeats = [r for r in load_jsonl(JUDGMENTS) if r.get("tag") == "judge_repeat_x5" and r.get("criteria_version") == "v3.7"]
    jr_in = sum(int((r.get("usage") or {}).get("input_tokens") or 0) for r in repeats)
    jr_out = sum(int((r.get("usage") or {}).get("output_tokens") or 0) for r in repeats)
    jr_cards = []
    by_case: dict[str, list] = {}
    for r in repeats:
        by_case.setdefault(r.get("case_id"), []).append(r)
    for cid in REPEAT_CASES:
        rows = sorted(by_case.get(cid, []), key=lambda x: x.get("repeat_idx") or 0)
        finals = [(x.get("output") or {}).get("final") for x in rows]
        want = settled[cid]["settled"]
        stage_flip = {}
        for sid in STAGES:
            vals = []
            for x in rows:
                st = {s["stage_id"]: s["verdict"] for s in (x.get("output") or {}).get("stages") or []}
                if st.get(sid):
                    vals.append(st[sid])
            stage_flip[sid] = flipped(vals) if vals else False
        l1_flip = {}
        for k in L1:
            vals = []
            for x in rows:
                failed = set((x.get("output") or {}).get("L1_failed") or [])
                if (x.get("output") or {}).get("final"):
                    vals.append("FAIL" if k in failed else "PASS")
            l1_flip[k] = flipped(vals) if vals else False
        jr_cards.append({
            "case_id": cid,
            "kind": KINDS[cid],
            "n": len(rows),
            "finals": finals,
            "agree_settled": sum(1 for v in finals if v == want),
            "flipped": int(flipped([v for v in finals if v])),
            "stage_flip": stage_flip,
            "l1_flip": l1_flip,
        })
    (OUT / "judge_repeat.json").write_text(json.dumps({"cases": jr_cards}, ensure_ascii=False, indent=2), encoding="utf-8")
    lines += [
        "## 판정 에이전트 흔들림 (같은 응답 5회)",
        "",
        f"- 판정 {len(repeats)}건 · 입력 토큰 {jr_in:,} · 출력 토큰 {jr_out:,} · 추정 비용 ${jr_in/1e6*GPT_IN + jr_out/1e6*GPT_OUT:.2f}",
        "",
    ]
    for r in jr_cards:
        changed = [k for k, v in {**{f"1층 {a}": b for a, b in r["l1_flip"].items()}, **{f"2층 {a}": b for a, b in r["stage_flip"].items()}}.items() if v]
        seq = " ".join(v or "-" for v in r["finals"])
        lines.append(f"- {r['case_id']} ({r['kind']}): 맞춘 판정과 같음 {r['agree_settled']}/5 · 뒤집힘 {r['flipped']} · {seq}")
        if changed:
            lines.append(f"  - 뒤집힌 단계: {', '.join(changed)}")
    lines.append("")
    (OUT / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"기록 {sum(len(v) for v in groups.values())} · 판정 {len(judgments)} · 반복판정 {len(repeats)} → {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
