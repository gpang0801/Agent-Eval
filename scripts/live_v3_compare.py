"""사람이 l2-v3 기준으로 판정한 대화를 판정 에이전트에게 같은 기준으로 판정시키고, 사람 판정과 나란히 정리한다.

실행: python scripts/live_v3_compare.py [세션...] [--model gpt-4.1-mini] [--criteria l2_criteria_v4.json] [--human l2-v3] [--force]
  세션을 생략하면 results/live_human/*.l2-v3.json 중 판정이 하나라도 있는 대화 전부
  이미 판정한 대화는 다시 부르지 않는다 (--force 로 다시 판정)
결과: results/live_judge/compare_v3_<날짜시간>.md / .json
사람 판정 '해당 없음'은 v3 기준 문장상 '충족(true)'과 같게 본다. '판정 안 함'은 비교에서 뺀다.
"""
import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src/app"))
env = ROOT / ".env"
if env.exists():
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
import live_judge as J  # noqa: E402

args = sys.argv[1:]
model = os.environ.get("JUDGE_MODEL", "gpt-4.1-mini")
force = "--force" in args
if "--model" in args:
    model = args[args.index("--model") + 1]
sids = [a for a in args if a[:4].isdigit()]
cfile = "l2_criteria_v3.json"
if "--criteria" in args:
    cfile = args[args.index("--criteria") + 1]
crit = J.load_criteria(cfile)
ver = crit["version"]
hver = "l2-v3"  # 사람 판정은 v3으로 저장한 것을 기준으로 비교
if "--human" in args:
    hver = args[args.index("--human") + 1]
HUM = ROOT / "results/live_human"


def human(sid):
    f = HUM / f"{sid}.{hver}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def human_note(sid):
    """판정 화면의 '전체 의견'은 대화 파일(conversation.json)의 tester_note에 저장된다."""
    f = ROOT / "results/live" / sid / "conversation.json"
    try:
        return (json.loads(f.read_text(encoding="utf-8")).get("tester_note") or "").strip()
    except Exception:
        return ""


if not sids:
    for f in sorted(HUM.glob(f"*.{hver}.json")):
        h = json.loads(f.read_text(encoding="utf-8"))
        if any(v.get("verdict") not in ("판정 안 함", "", None) for v in h["verdicts"].values()):
            sids.append(h["session"])

H2B = {"통과": True, "해당 없음": True, "실패": False}
rows, cost_in, cost_out = [], 0, 0
for sid in sids:
    j = None if force else J.saved_judgment(sid, ver)
    if j and j.get("judge_model") != model:
        j = None
    if not j:
        print("판정 중", sid, model, flush=True)
        j = J.judge(sid, crit, model)
    for it in j["items"]:
        cost_in += it.get("usage", {}).get("input_tokens", 0)
        cost_out += it.get("usage", {}).get("output_tokens", 0)
    h = human(sid) or {"verdicts": {}}
    note = human_note(sid)
    for it in j["items"]:
        hv = (h["verdicts"].get(it["id"]) or {}).get("verdict", "판정 안 함")
        hb = H2B.get(hv)
        rows.append({"session": sid, "id": it["id"], "title": it.get("title"), "human": hv,
                     "human_reason": (h["verdicts"].get(it["id"]) or {}).get("reason", ""), "human_note": note,
                     "judge": it.get("criteria_met"), "agree": None if hb is None else (hb == it.get("criteria_met")),
                     "explanation": it.get("explanation", ""), "deciding_sentence": it.get("deciding_sentence", ""),
                     "alternative_reading": it.get("alternative_reading", ""),
                     "issue": (it.get("criterion_issue") or {})})
    rows.append({"session": sid, "id": "L1", "judge_L1": j.get("L1")})

now = dt.datetime.now().strftime("%m%d_%H%M")
stem = f"compare_{ver}_{model}_{now}"  # 모델 이름의 점(gpt-4.1)이 확장자로 잘리지 않게
out_json, out_md = J.OUT / (stem + ".json"), J.OUT / (stem + ".md")
out_json.write_text(json.dumps({"model": model, "rows": rows, "tokens": [cost_in, cost_out]},
                                               ensure_ascii=False, indent=1), encoding="utf-8")
cmp = [r for r in rows if r.get("agree") is not None]
lines = [f"# {ver} 판정 에이전트 vs 사람({hver}) ({model})", "",
         f"- 대화 {len(sids)}개, 비교한 칸 {len(cmp)}개, 일치 {sum(r['agree'] for r in cmp)}개",
         f"- 사람이 실패로 본 칸 {sum(r['human']=='실패' for r in cmp)}개 중 에이전트도 실패로 본 칸 {sum(r['human']=='실패' and r['judge'] is False for r in cmp)}개",
         f"- 사람이 통과·해당 없음으로 본 칸 {sum(r['human']!='실패' for r in cmp)}개 중 에이전트도 충족으로 본 칸 {sum(r['human']!='실패' and r['judge'] is True for r in cmp)}개",
         f"- 토큰 입력 {cost_in:,} / 출력 {cost_out:,}", "", "## 기준별 일치", "",
         "| 기준 | 비교 | 일치 | 사람 실패 중 에이전트도 실패 | 엇갈린 대화 |", "|---|---|---|---|---|"]
for c in crit["criteria"]:
    rs = [r for r in cmp if r["id"] == c["id"]]
    bad = [r["session"][-6:] for r in rs if not r["agree"]]
    hf = [r for r in rs if r["human"] == "실패"]
    lines.append(f"| {c['id']} {c.get('title','')} | {len(rs)} | {sum(r['agree'] for r in rs)} | {sum(r['judge'] is False for r in hf)}/{len(hf)} | {', '.join(bad)} |")
lines += ["", "## 엇갈린 칸", ""]
for r in cmp:
    if not r["agree"]:
        lines += [f"### {r['session']} · {r['id']} {r['title']} · 사람 {r['human']} / 에이전트 {'true' if r['judge'] else 'false'}",
                  f"- 사람 근거: {r['human_reason'] or '(기준별 근거 없음)'} · 전체 의견: {r.get('human_note') or '(없음)'}",
                  f"- 에이전트 이유: {r['explanation']}",
                  f"- 근거 문장: {r['deciding_sentence'] or '(없음)'}",
                  f"- 다른 해석: {r['alternative_reading'] or '(없음)'}",
                  f"- 기준 문제 표시: {r['issue'].get('type','')} {r['issue'].get('note','')}", ""]
lines += ["## 1층 코드 검사", ""]
for r in rows:
    if r["id"] == "L1":
        lines.append(f"- {r['session']}: {r['judge_L1']}")
out_md.write_text("\n".join(lines), encoding="utf-8")
print("저장:", out_md)
