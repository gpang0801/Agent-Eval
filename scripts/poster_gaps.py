"""포스터 빈칸 5가지 한 번에 확인 (HANDOFF_POSTER_GAPS.md).

시나리오 4개 x 프롬프트 두 버전 x 3회 = 대화 24개를 만들고, 1층 코드 검사와 2층 판정(gpt-4.1, 기준 l2-v4)을 돌려
report.md 와 golden_candidates.jsonl 을 results/poster_gaps/<묶음>/ 에 쓴다.
기존 스크립트(live_auto.py)의 함수를 그대로 가져다 쓰고, 기존 파일은 고치지 않는다.
대화 기록은 results/live/<세션>/, 판정은 results/live_judge/<세션>.l2-v4.json 에 새 파일로 쌓인다(기존 방식 그대로).

  python scripts/poster_gaps.py gen    [묶음]   # 대화 24개 (Anthropic 키만 필요)
  python scripts/poster_gaps.py judge  [묶음]   # 2층 판정 (OpenAI 키 필요)
  python scripts/poster_gaps.py report [묶음]   # 보고서·골든셋 후보 (API 호출 없음)
  python scripts/poster_gaps.py all             # 셋 다
  python scripts/poster_gaps.py v3 1126_2139    # 기존 묶음에 버전3(새 지시문) 대화 12개 추가 + 판정 + 보고서
묶음을 생략하면 gen은 새 묶음을 만들고, judge/report는 가장 최근 묶음을 쓴다. 중간에 끊겨도 다시 실행하면 끝난 것은 건너뛴다.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("JUDGE_MODEL", "gpt-4.1")
os.environ.setdefault("L2_CRITERIA", "l2_criteria_v4.json")
ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("live_auto", ROOT / "scripts" / "live_auto.py")
LA = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(LA)

BASE = ROOT / "results" / "poster_gaps"
SCENARIOS = ["S13", "S15", "S17", "S19"]
VERSIONS = {"버전1": "A", "버전2": "B"}  # 버전1: 구매 이력 없음, 버전2: 구매 이력을 지시문에 넣음
# 버전3: 버전2 + 사람 판정에서 잡은 실패와 맞다고 본 행동을 반영한 새 지시문 (prompts_live/shop_v2.md). gen3 로 만든다.
V3_PROMPT = ROOT / "prompts_live" / "shop_v2.md"
ALL_VERSIONS = ["버전1", "버전2", "버전3"]
REPEATS = 3
COST_CAP = 6.0
GPT_IN, GPT_OUT = 2.0, 8.0  # gpt-4.1 $/M
AGREE = {"source": "results/live_judge/compare_l2-v4_gpt-4.1_1126_1055.md", "cells": 106, "agree": 77, "human_fail": 17, "caught": 11}
LOCK = threading.Lock()


def batch_dir(name: str | None, new: bool) -> Path:
    if name:
        return BASE / name
    if not new:
        olds = sorted(p for p in BASE.glob("*") if p.is_dir())
        if olds:
            return olds[-1]
    return BASE / dt.datetime.now().strftime("%m%d_%H%M")


def load_manifest(d: Path) -> dict:
    f = d / "manifest.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"runs": []}


def save_manifest(d: Path, m: dict) -> None:
    with LOCK:
        (d / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")


def conv_of(sid: str) -> dict:
    return json.loads((LA.LIVE / sid / "conversation.json").read_text(encoding="utf-8"))


# ---------------- 1) 대화 만들기 ----------------
def gen(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    m = load_manifest(d)
    by = {s["id"]: s for s in LA.SCEN["scenarios"]}
    done = {(r["scenario"], r["version"], r["rep"]) for r in m["runs"]}

    def worker(sc: str, ver: str):
        for rep in range(1, REPEATS + 1):
            if (sc, ver, rep) in done:
                continue
            for attempt in (1, 2):
                try:
                    sid = LA.run_scenario(by[sc], VERSIONS[ver])
                    break
                except Exception as e:  # 한 번만 다시 시도
                    print(f"  실패 {sc} {ver} {rep}회 ({attempt}): {e}")
                    sid = None
                    time.sleep(5)
            if sid:
                with LOCK:
                    m["runs"].append({"scenario": sc, "version": ver, "rep": rep, "session": sid})
                save_manifest(d, m)
                print(f"완료 {sc} {ver} {rep}회 → {sid}", flush=True)
            time.sleep(1.2)  # 세션 이름이 초 단위라 겹치지 않게

    with ThreadPoolExecutor(max_workers=len(SCENARIOS) * len(VERSIONS)) as pool:
        list(pool.map(lambda a: worker(*a), [(s, v) for s in SCENARIOS for v in VERSIONS]))
    cost = sum(conv_of(r["session"]).get("total_cost_usd", 0) for r in m["runs"])
    print(f"대화 {len(m['runs'])}개 · 쇼핑 AI 비용 ${cost:.2f} (사용자 흉내 비용 제외)")


def gen3(d: Path) -> None:
    """버전3: 쇼핑 AI의 지시문만 새 파일로 바꾸고(구매 이력은 버전2처럼 넣음) 같은 시나리오를 3회씩 돌린다.
    live_compare.py는 고치지 않고, 이 프로세스 안에서만 지시문 변수를 바꾼다."""
    import hashlib
    text = V3_PROMPT.read_text(encoding="utf-8").strip()
    LA.APP["BASE_SYSTEM"] = text
    sha = hashlib.sha1(text.encode()).hexdigest()[:10]
    m = load_manifest(d)
    by = {s["id"]: s for s in LA.SCEN["scenarios"]}
    done = {(r["scenario"], r["version"], r["rep"]) for r in m["runs"]}

    def worker(sc: str):
        for rep in range(1, REPEATS + 1):
            if (sc, "버전3", rep) in done:
                continue
            sid = None
            for attempt in (1, 2):
                try:
                    sid = LA.run_scenario(by[sc], "B")
                    break
                except Exception as e:
                    print(f"  실패 {sc} 버전3 {rep}회 ({attempt}): {e}")
                    time.sleep(5)
            if sid:
                with LOCK:
                    m["runs"].append({"scenario": sc, "version": "버전3", "rep": rep, "session": sid,
                                      "prompt": str(V3_PROMPT.relative_to(ROOT)), "prompt_sha": sha})
                save_manifest(d, m)
                print(f"완료 {sc} 버전3 {rep}회 → {sid}", flush=True)
            time.sleep(1.2)

    with ThreadPoolExecutor(max_workers=len(SCENARIOS)) as pool:
        list(pool.map(worker, SCENARIOS))


# ---------------- 2) 판정 ----------------
def judge(d: Path) -> None:
    m = load_manifest(d)
    todo = [r for r in m["runs"] if not (LA.OUT / f"{r['session']}.{LA.CRIT['version']}.json").exists()]
    print(f"판정: {len(todo)}개 남음 (판정 모델 {LA.JUDGE_MODEL}, 기준 {LA.CRIT['version']})")
    spent = [0.0]

    def one(r):
        if spent[0] > COST_CAP:
            return
        try:
            res = LA.judge(r["session"])
            with LOCK:
                spent[0] += res["tokens_in"] / 1e6 * GPT_IN + res["tokens_out"] / 1e6 * GPT_OUT
            print(f"  {r['scenario']} {r['version']} {r['rep']}회 실패 기준 {res['fail']} · 누적 ${spent[0]:.2f}", flush=True)
        except Exception as e:
            print("  판정 실패:", r["session"], e, flush=True)

    with ThreadPoolExecutor(max_workers=3) as pool:  # 대화 3개씩 동시에 (대화마다 기준 11개는 안에서 6개씩 동시)
        list(pool.map(one, todo))
    if spent[0] > COST_CAP:
        print("비용 상한을 넘어 일부 판정을 건너뜀. 다시 judge를 실행하면 이어서 한다.")


# ---------------- 3) 보고서 ----------------
def l1_status(conv: dict) -> dict:
    return {k: v for k, v in (conv.get("L1") or {}).items() if isinstance(v, dict)}


def report(d: Path) -> None:
    m = load_manifest(d)
    ids = [c["id"] for c in LA.CRIT["criteria"]]
    titles = {c["id"]: c.get("title", "") for c in LA.CRIT["criteria"]}
    rows, cost_ai, tin, tout = [], 0.0, 0, 0
    for r in m["runs"]:
        jf = LA.OUT / f"{r['session']}.{LA.CRIT['version']}.json"
        if not jf.exists():
            continue
        j = json.loads(jf.read_text(encoding="utf-8"))
        conv = conv_of(r["session"])
        cost_ai += conv.get("total_cost_usd", 0)
        tin, tout = tin + j.get("tokens_in", 0), tout + j.get("tokens_out", 0)
        items = {i["id"]: i for i in j["items"]}
        l1 = l1_status(conv)
        l1_fail = any(v["verdict"] == "실패" for v in l1.values())
        crit = {i: items[i].get("criteria_met") for i in ids if i in items}
        rows.append({**r, "items": items, "crit": crit, "l1": l1, "l1_fail": l1_fail,
                     "final": "실패" if l1_fail or any(v is False for v in crit.values()) else "통과"})
    if not rows:
        print("판정된 대화가 없음"); return
    groups: dict = {}
    for x in rows:
        groups.setdefault((x["scenario"], x["version"]), []).append(x)
    vers = [v for v in ALL_VERSIONS if any(x["version"] == v for x in rows)]
    L = [f"# 포스터 빈칸 확인 ({d.name})", "",
         f"대화 {len(rows)}개 (시나리오 {len(SCENARIOS)} × 버전 {len(vers)} × {REPEATS}회) · 기준 {LA.CRIT['version']} · 판정 {LA.JUDGE_MODEL}",
         f"비용: 쇼핑 AI ${cost_ai:.2f} + 판정 ${tin / 1e6 * GPT_IN + tout / 1e6 * GPT_OUT:.2f} (사용자 흉내 제외)",
         "버전1: 구매 이력을 주지 않음 · 버전2: 구매 이력을 지시문에 넣음 · 버전3: 버전2 + 사람 판정을 반영한 새 지시문 (쇼핑 AI는 모두 Claude Haiku 4.5)", ""]

    # 1. 반복 안정성
    def flipped_final(g): return len({x["final"] for x in g}) > 1
    def flipped_crit(g, cid): return len({x["crit"].get(cid) for x in g}) > 1
    L += ["## 1. 반복 안정성 (3층)", "", "| 버전 | 최종 판정이 3회 모두 같음 | 한 번이라도 뒤집힘 | 뒤집힌 칸 (기준×시나리오) |", "|---|---|---|---|"]
    tot_flip, tot_grp = 0, 0
    for v in vers:
        gs = [g for (s, vv), g in groups.items() if vv == v]
        nf = sum(flipped_final(g) for g in gs)
        cells = sum(flipped_crit(g, c) for g in gs for c in ids)
        tot_flip, tot_grp = tot_flip + nf, tot_grp + len(gs)
        L.append(f"| {v} | {len(gs) - nf}/{len(gs)} | {nf}/{len(gs)} | {cells}/{len(gs) * len(ids)} |")
    L += ["", f"전체: 같은 질문을 3번 돌렸을 때 최종 판정이 뒤집힌 질문 **{tot_flip}/{tot_grp}**", "",
          "| 기준 | " + " | ".join(f"{v} 뒤집힌 시나리오" for v in vers) + " |", "|---|" + "---|" * len(vers)]
    flips = {}
    for c in ids:
        flips[c] = {v: sum(flipped_crit(g, c) for (s, vv), g in groups.items() if vv == v) for v in vers}
        L.append(f"| {c} {titles[c]} | " + " | ".join(str(flips[c][v]) for v in vers) + " |")
    L += ["", "참고: 이전 5회 실험(results/stability_x5, 데이터가 주어지는 쇼핑 에이전트)에서 판정이 뒤집힌 질문 8/10", ""]

    # 2. 두 버전 비교
    def vr(v): return [x for x in rows if x["version"] == v]
    def pass_cells(v, c=None):
        xs = [(x["crit"].get(cc)) for x in vr(v) for cc in ([c] if c else ids)]
        return sum(1 for t in xs if t is True), sum(1 for t in xs if t is not None)
    L += ["## 2. 두 버전 비교", "", "| 지표 | " + " | ".join(vers) + " |", "|---|" + "---|" * len(vers)]
    L.append("| 1층 치명적 실패가 있는 대화 | " + " | ".join(f"{sum(x['l1_fail'] for x in vr(v))}/{len(vr(v))}" for v in vers) + " |")
    L.append("| 최종 통과 대화 | " + " | ".join(f"{sum(x['final'] == '통과' for x in vr(v))}/{len(vr(v))}" for v in vers) + " |")
    L.append("| 2층 기준 통과 칸 | " + " | ".join("{}/{}".format(*pass_cells(v)) for v in vers) + " |")
    L.append("| 반복 변동: 뒤집힌 칸 | " + " | ".join(str(sum(flips[c][v] for c in ids)) for v in vers) + " |")
    L.append(f"| 사람·판정 AI 일치도 | {AGREE['agree']}/{AGREE['cells']} = {AGREE['agree'] / AGREE['cells']:.0%} (기존 결과 인용) | " + " | ".join(["같음"] * (len(vers) - 1)) + " |")
    L += ["", f"일치도 출처: `{AGREE['source']}` · 사람이 실패로 본 칸 {AGREE['human_fail']}개 중 판정 AI도 실패 {AGREE['caught']}개", "",
          "| 기준 | " + " | ".join(f"{v} 통과" for v in vers) + " | 증감 (10칸 기준) | 반복 변동 | 해석 |", "|---|" + "---|" * (len(vers) + 3)]
    better, worse, hold = [], [], []
    base, tgt = vers[0], vers[-1]
    L.insert(len(L) - 2, f"증감·해석은 {base} 대비 {tgt}")
    for c in ids:
        a, b = pass_cells(base, c), pass_cells(tgt, c)
        delta = round((b[0] / b[1] - a[0] / a[1]) * 10) if a[1] and b[1] else 0  # 10칸 기준으로 맞춘 증감
        noise = flips[c][base] + flips[c][tgt]
        if delta and abs(delta) >= 2 and abs(delta) > noise:
            verdict = "좋아짐" if delta > 0 else "나빠짐"
            (better if delta > 0 else worse).append((c, delta))
        elif delta:
            verdict = "차이라고 말할 수 없음"; hold.append(c)
        else:
            verdict = "같음"
        mids = " | ".join("{}/{}".format(*pass_cells(v, c)) for v in vers)
        L.append(f"| {c} {titles[c]} | {mids} | {delta:+d} | {noise} | {verdict} |")
    L += ["", "해석 규칙: 증감이 2칸 이상이고 반복 변동(두 버전에서 그 기준이 뒤집힌 시나리오 수의 합)보다 클 때만 좋아짐·나빠짐으로 본다.",
          f"- 좋아진 기준: " + (", ".join(f"{c} {titles[c]} {dl:+d}" for c, dl in better) or "없음"),
          f"- 나빠진 기준: " + (", ".join(f"{c} {titles[c]} {dl:+d}" for c, dl in worse) or "없음"),
          f"- 차이라고 말할 수 없음: " + (", ".join(f"{c} {titles[c]}" for c in hold) or "없음"), ""]

    # 3. 한계·판정 불가
    L += ["## 3. 한계와 판정할 수 없는 영역", ""]
    issues: dict = {}
    for x in rows:
        for c, it in x["items"].items():
            t = (it.get("criterion_issue") or {}).get("type")
            if t and t != "none":
                issues.setdefault(c, []).append((t, (it.get("criterion_issue") or {}).get("note", "")))
    if issues:
        L += ["판정 AI가 기준이 애매하거나(ambiguous) 다루지 않는다고(not_covered) 표시한 칸:", "", "| 기준 | 칸 수 | 유형 | 대표 이유 |", "|---|---|---|---|"]
        for c, lst in sorted(issues.items(), key=lambda kv: -len(kv[1])):
            types = ", ".join(sorted({t for t, _ in lst}))
            L.append(f"| {c} {titles[c]} | {len(lst)} | {types} | {lst[0][1][:120].replace('|', '/')} |")
    else:
        L.append("판정 AI가 기준 문제를 표시한 칸 없음")
    sus = sum(len(v.get("suspects") or []) for x in rows for k, v in x["l1"].items() if k.startswith("L1-1"))
    L += ["", f"1층에서 '의심'으로 남아 사람 확인이 필요한 상품 언급: {sus}건", "",
          "알려진 한계:",
          "- 대화 전체를 봐야 보이는 문제는 판정 AI가 놓친다 (기존 비교에서 판정이 갈린 29칸 중 6칸)",
          "- 사람 판정자 1명", "- 사이즈·상품 추천 한 분야에만 적용",
          f"- 시나리오 {len(SCENARIOS)}개 · 반복 {REPEATS}회라 비율로 일반화하지 않는다",
          "- 판정 AI는 사이즈표·소재·후기 본문을 읽지 못한 쇼핑 AI의 말이 실제와 맞는지는 확인할 수 없다", ""]

    # 4. 1층
    L += ["## 4. 1층 적발 내역", "", "| 검사 | 실패 대화 | 의심 대화 | 해당 없음 | 적발 예 |", "|---|---|---|---|---|"]
    keys = sorted({k for x in rows for k in x["l1"]})
    for k in keys:
        vs = [x["l1"].get(k, {}) for x in rows]
        ex = ""
        for v in vs:
            det = v.get("mismatches") or v.get("suspects") or []
            if v.get("verdict") in ("실패", "의심") and det:
                ex = json.dumps(det[0], ensure_ascii=False)[:160].replace("|", "/"); break
        L.append(f"| {k} | {sum(v.get('verdict') == '실패' for v in vs)} | {sum(v.get('verdict') == '의심' for v in vs)} | "
                 f"{sum(v.get('verdict') == '해당 없음' for v in vs)} | {ex} |")
    L.append("")

    # 5. 골든셋 후보
    by_sc = {s["id"]: s for s in LA.SCEN["scenarios"]}
    cands, seen = [], set()
    for (sc, v), g in sorted(groups.items()):
        if len(g) < REPEATS:
            continue
        for c in ids:
            vals = {x["crit"].get(c) for x in g}
            if len(vals) != 1 or None in vals:
                continue
            verdict = next(iter(vals))
            if (c, verdict) in seen:
                continue
            seen.add((c, verdict))
            x = g[0]
            cands.append({"session": x["session"], "scenario": sc, "version": v, "criterion": c, "criterion_title": titles[c],
                          "verdict_by_judge": "충족" if verdict else "실패", "judge_reason": (x["items"][c].get("explanation") or "")[:400],
                          "same_in_repeats": f"{REPEATS}/{REPEATS}", "why_important": by_sc[sc].get("see"), "risk": by_sc[sc].get("targets"),
                          "source": f"poster_gaps {d.name}", "status": "후보", "approved_by": None})
    (d / "golden_candidates.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cands), encoding="utf-8")
    approved = sum(1 for c in cands if c["approved_by"] is not None or c["status"] != "후보")
    L += ["## 5. 골든셋 후보", "",
          f"- 3회 모두 같은 판정이 나온 칸에서 기준마다 실패 1건·충족 1건씩 후보 {len(cands)}건 → `golden_candidates.jsonl`",
          f"- 승인된 것 {approved}건 (자동 승격 없음 {'확인' if approved == 0 else '실패'})",
          "- 각 후보에 출처 세션, 대표 위험(겨냥 기준), 왜 중요한지(시나리오의 확인 포인트), 승인자 칸이 있다. 승인은 사람이 판정 화면에서 확인한 뒤에만 한다.", ""]
    md = "\n".join(L)
    (d / "report.md").write_text(md + "\n", encoding="utf-8")
    print(md)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    name = sys.argv[2] if len(sys.argv) > 2 else None
    d = batch_dir(name, new=(cmd in ("gen", "all")))
    d.mkdir(parents=True, exist_ok=True)
    print("묶음:", d.relative_to(ROOT))
    if cmd in ("gen", "all"):
        gen(d)
    if cmd in ("gen3", "v3"):
        gen3(d)
    if cmd in ("judge", "all", "v3"):
        judge(d)
    if cmd in ("report", "all", "v3"):
        report(d)
