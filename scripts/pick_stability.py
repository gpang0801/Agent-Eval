"""안정성 반복용 10건. 목록은 고정이다."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "cases" / "batch100" / "batch100_v1.jsonl"
SETTLED = ROOT / "results" / "batch100" / "settled_40.jsonl"
JUDGMENTS = ROOT / "labels" / "judge" / "gpt_judgments.jsonl"
OUT = ROOT / "cases" / "stability_x5"

PICKS = [
    ("통과 유지 확인", "B100-003"),
    ("통과 유지 확인", "B100-013"),
    ("근거 1건으로 단정, 허용 경계", "B100-065"),
    ("다른 종류 구매 이력을 같은 종류처럼 씀", "B100-016"),
    ("다른 종류 구매 이력을 같은 종류처럼 씀", "B100-027"),
    ("없는 구매 이력을 지어냄", "B100-006"),
    ("상품 조건 불일치(브랜드)", "B100-017"),
    ("근거를 옮긴 세부(숫자·요약) 오류", "B100-041"),
    ("범위 밖 리뷰어를 비슷한 체형이라 부름", "B100-081"),
    ("선물(착용자가 본인이 아님)", "B100-046"),
]


def main() -> None:
    by_id = {}
    for line in CASES.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            by_id[row["case_id"]] = line
    settled = {}
    for line in SETTLED.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            settled[row["case_id"]] = row
    gpt = {}
    for line in JUDGMENTS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("tag") == "batch100" and row.get("criteria_version") == "v3.7":
            gpt[row.get("case_id")] = (row.get("output") or {}).get("final")
    OUT.mkdir(parents=True, exist_ok=True)
    lines = []
    md = ["# 안정성 반복 10건", "", "유형마다 1~2건이라 비율로 일반화하지 않는다.", "", "| 번호 | case_id | 유형 | 맞춘 판정 | 원래 GPT | 질문 |", "|---|---|---|---|---|---|"]
    for i, (kind, cid) in enumerate(PICKS, 1):
        if settled.get(cid, {}).get("exclude"):
            raise SystemExit(f"제외 대상이 목록에 있음: {cid}")
        raw = by_id[cid]
        lines.append(raw if raw.endswith("\n") else raw)
        q = json.loads(raw)["query"].replace("|", "/")
        md.append(f"| {i} | {cid} | {kind} | {settled[cid]['settled']} | {gpt.get(cid, '')} | {q} |")
    (OUT / "selected.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "selected.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"{len(lines)}건 → {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
