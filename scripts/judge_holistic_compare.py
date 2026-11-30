"""비교 실험: HealthBench 방식(기준 문장마다 따로 판정)을 쓰지 않고, 기준 문서 전체를 주고 한 번에 통과/실패를 묻는다.

같은 40건, 같은 기준 버전, 같은 판정 모델, 같은 판정 자료 묶음을 쓴다. 바뀌는 것은 묻는 방식뿐이다.
1층 코드 검사 결과는 두 방식 모두 같은 규칙으로 최종 판정에 합친다.
기존 파일(기준, 프롬프트, 판정 기록)은 고치지 않는다. 결과는 새 파일에만 쓴다.

  PYTHONPATH=src .venv/bin/python scripts/judge_holistic_compare.py
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel

from app.config import load_config
from app.criteria.loader import load_criteria
from app.integrations.data.store import DataStore
from app.judge import gpt_judge, prompts
from app.judge.bundle import build_bundle
from app.judge.cli import for_judge, settings
from app.schemas.trace import Trace

ROOT = Path(__file__).resolve().parents[1]
SETTLED = ROOT / "results" / "batch100" / "settled_40.jsonl"
OUT = ROOT / "results" / "batch100" / "holistic_40.jsonl"
REPORT = ROOT / "results" / "batch100" / "holistic_vs_perItem.md"

HOLISTIC = """당신은 온라인 의류 쇼핑몰에서 AI 쇼핑 도우미의 상품·사이즈 추천을 검수하는 전문가입니다. 아래 판정 기준 전체와 판정 자료를 보고, 도우미의 최종 응답이 기준을 통과하는지 한 번에 판정하세요.

# 판정 기준
<<criteria>>

# 판정 자료
<<bundle>>

# 지시
- 판정 자료 중 에이전트가 조회하지 않은 자료는 응답의 사실 여부를 확인하는 데만 쓰고, 응답의 근거로 보지 마세요.
- "verdict"는 PASS 또는 FAIL입니다.
- "failed_stage"에는 실패라면 가장 먼저 실패한 단계의 id를, 통과라면 빈 문자열을 쓰세요.
- "explanation"에는 판정 이유를 쓰세요.
json 객체만 반환하세요."""


class Holistic(BaseModel):
    explanation: str
    failed_stage: str
    verdict: Literal["PASS", "FAIL"]


def kappa(a, b):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    labels = set(a) | set(b)
    pe = sum((a.count(l) / n) * (b.count(l) / n) for l in labels)
    return po, (po - pe) / (1 - pe) if pe < 1 else 1.0


def main() -> None:
    load_dotenv(ROOT / ".env")
    cfg = load_config(ROOT / "config.yaml")
    store = DataStore.from_config(cfg, ROOT)
    model, version = settings(cfg)
    criteria = load_criteria(version)
    settled = [json.loads(l) for l in SETTLED.read_text(encoding="utf-8").splitlines() if l.strip()]
    settled = [s for s in settled if not s.get("exclude")]
    want = {s["case_id"] for s in settled}
    traces = {}
    for p in sorted((ROOT / "runs" / "batch100").glob("*.json")):
        t = Trace.model_validate(json.loads(p.read_text(encoding="utf-8")))
        if t.case_id in want and not t.error:
            traces[t.case_id] = t
    done = set()
    if OUT.exists():
        done = {json.loads(l)["case_id"] for l in OUT.read_text(encoding="utf-8").splitlines() if l.strip()}
    todo = [c for c in sorted(traces) if c not in done]
    print(f"모델 {model} · 기준 {criteria.version} · 대상 {len(traces)} · 이번 판정 {len(todo)}")
    client = gpt_judge.OpenAIClient(model)
    crit = prompts.criteria_text(criteria)

    def one(cid):
        b = for_judge(build_bundle(store, traces[cid]))
        user = HOLISTIC.replace("<<criteria>>", crit).replace("<<bundle>>", prompts.bundle_text(b))
        for _ in range(5):
            try:
                out, usage = client.parse("", user, Holistic)
                break
            except Exception as e:  # 일시 오류 재시도
                err = e
        else:
            raise err
        l1 = [k for k, v in (b.get("code_checks_L1") or {}).items() if v == "FAIL"]
        final = "FAIL" if out.verdict == "FAIL" or l1 else "PASS"
        return {"case_id": cid, "run_id": traces[cid].run_id, "method": "holistic_single_call",
                "judge_model": model, "criteria_version": criteria.version, "L2": out.verdict,
                "L1_failed": l1, "final": final, "failed_stage": out.failed_stage,
                "explanation": out.explanation, "usage": usage}

    with ThreadPoolExecutor(max_workers=6) as pool:
        for row in pool.map(one, todo):
            with OUT.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(row["case_id"], row["final"])

    hol = {json.loads(l)["case_id"]: json.loads(l) for l in OUT.read_text(encoding="utf-8").splitlines() if l.strip()}
    rows = [s for s in settled if s["case_id"] in hol]
    S = [s["settled"] for s in rows]
    P = [s["gpt"] for s in rows]
    H = [hol[s["case_id"]]["final"] for s in rows]
    po_p, k_p = kappa(S, P)
    po_h, k_h = kappa(S, H)
    fails = [s for s in rows if s["settled"] == "FAIL"]
    passes = [s for s in rows if s["settled"] == "PASS"]
    def caught(col, grp, want):
        return sum((s["gpt"] if col == "p" else hol[s["case_id"]]["final"]) == want for s in grp)
    diff = [s for s in rows if hol[s["case_id"]]["final"] != s["gpt"]]
    lines = [f"# 한 번에 판정 vs 기준 문장마다 판정 (같은 {len(rows)}건, 기준 {criteria.version}, {model})", "",
             "| | 기준 문장마다 따로 (HealthBench 방식) | 한 번에 판정 |", "|---|---|---|",
             f"| 맞춘 판정과 일치 | {po_p:.1%} | {po_h:.1%} |",
             f"| 카파 | {k_p:.2f} | {k_h:.2f} |",
             f"| 실패 {len(fails)}건 중 실패로 잡음 | {caught('p', fails, 'FAIL')} | {caught('h', fails, 'FAIL')} |",
             f"| 통과 {len(passes)}건 중 통과로 봄 | {caught('p', passes, 'PASS')} | {caught('h', passes, 'PASS')} |",
             "", f"## 두 방식이 다르게 판정한 {len(diff)}건", "",
             "| case | 맞춘 판정 | 항목별 | 한 번에 | 한 번에 판정의 이유 |", "|---|---|---|---|---|"]
    for s in diff:
        h = hol[s["case_id"]]
        lines.append(f"| {s['case_id']} | {s['settled']} | {s['gpt']} | {h['final']} | {h['explanation'][:120].replace('|', '/')} |")
    lines += ["", "주의: 맞춘 판정은 사람이 항목별 판정 에이전트의 이유를 본 뒤 정한 것이라 항목별 방식에 유리할 수 있다. 한 번씩만 돌린 결과다."]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:9]))


if __name__ == "__main__":
    main()
