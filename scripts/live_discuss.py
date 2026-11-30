"""내가 대화에 단 의견(tester_note)을 판정 에이전트에게 보여 주고, 지적마다 동의하는지 근거와 함께 묻는다.
1부의 '단계 의논'(src/app/judge/prompts.py DISCUSS_RULES) 규칙을 그대로 따른다: 사람이라는 이유로 동의하지 않고, 자료를 인용할 수 있을 때만 동의.

실행: python scripts/live_discuss.py [세션...]   (생략하면 의견이 있는 2부 대화 전부, 200405는 제외)
결과: results/live_judge/discuss_<날짜시간>.md 와 <세션>.discuss.json
"""
import datetime as dt
import json
import sys
import types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_src = (ROOT / "scripts/live_auto.py").read_text(encoding="utf-8").split("if __name__ ==")[0]
G = {"__file__": str(ROOT / "scripts/live_auto.py"), "__name__": "live_auto_core"}
exec(compile(_src, "live_auto.py", "exec"), G)
from app.judge.prompts import DISCUSS_RULES  # noqa: E402

LIVE, OUT, CRIT, live_l1 = G["LIVE"], G["OUT"], G["CRIT"], G["live_l1"]
SKIP = {"1125_200405"}  # 의견이 제 분석 문장을 옮긴 것이라 독립된 사람 의견이 아님

PROMPT = """<<rules>>

# 이번 의논
아래 대화를 당신이 기준 항목별로 이미 판정했습니다. 사람(평가자)이 같은 대화를 보고 자유롭게 의견을 남겼습니다.
사람 의견을 지적 하나씩 나누고, 지적마다 자료를 다시 확인해 동의하는지 답하세요.

# 기준 (<<version>>)
<<criteria>>

# 판정 자료
<<bundle>>

# 당신의 이전 판정 (기준별)
<<judgments>>

# 사람 의견
<<note>>

# 지시
json 객체 하나만 반환하세요. 필드:
- "points": 사람 의견의 지적 목록. 각 항목:
  {"point": 지적 요약, "agree": "동의" | "부분 동의" | "반대", "evidence": 판단 근거가 된 대화나 자료 문장을 그대로 인용,
   "criterion": 이 지적을 판정하는 기준 id (없으면 "없음"),
   "earlier": 이 기준에 대한 당신의 이전 판정이 이 지적과 맞았는지 "맞음" | "놓침" | "해당 없음",
   "why_missed": 놓쳤다면 이유 "기준 문장이 애매함" | "기준에 없는 내용" | "판정 자료에 없는 정보" | "내 판정 실수" (놓치지 않았으면 빈 문자열),
   "suggest": 기준 문장을 고쳐야 하면 고친 문장 (이 대화의 상품명·값은 넣지 말 것, 없으면 빈 문자열)}
- "judge_extra": 사람이 언급하지 않았지만 당신이 여전히 문제라고 보는 것 (최대 3개). 각 항목 {"criterion": id, "problem": 내용, "evidence": 인용}
- "summary": 사람 의견과 당신 판정의 차이를 한두 문장으로."""


def last_judgment(sid: str) -> tuple[str, list]:
    for v in ("l2-v2", None):
        f = OUT / (f"{sid}.{v}.json" if v else f"{sid}.json")
        if f.exists():
            r = json.loads(f.read_text(encoding="utf-8"))
            return r.get("criteria_version", v or "l2-v1"), [
                {"id": x["id"], "criteria_met": x.get("criteria_met"), "explanation": (x.get("explanation") or "")[:400]} for x in r.get("items", [])]
    return "없음", []


def discuss(sid: str) -> dict:
    d = LIVE / sid
    conv = live_l1.load_conv(d)
    note = (conv.get("tester_note") or "").strip()
    ver, judg = last_judgment(sid)
    p = (PROMPT.replace("<<rules>>", DISCUSS_RULES).replace("<<version>>", CRIT["version"])
         .replace("<<criteria>>", "\n".join(f"- {c['id']} {c['text']}" for c in CRIT["criteria"]))
         .replace("<<bundle>>", json.dumps(G["bundle"](conv, d), ensure_ascii=False, indent=1))
         .replace("<<judgments>>", json.dumps(judg, ensure_ascii=False) + f"\n(이전 판정 기준 버전: {ver})")
         .replace("<<note>>", note))
    out, u = G["openai_json"](G["JUDGE_MODEL"], p)
    res = {"session": sid, "judge_model": G["JUDGE_MODEL"], "criteria_version": CRIT["version"], "earlier_version": ver,
           "note": note, **out, "usage": u, "at": dt.datetime.now().isoformat(timespec="seconds")}
    (OUT / f"{sid}.discuss.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def report(rs: list) -> None:
    L = ["# 사람 의견 ↔ 판정 에이전트 의논", "", f"기준 {CRIT['version']} · 판정 모델 {G['JUDGE_MODEL']}", "",
         "| 대화 | 지적 | 판정 에이전트 | 기준 | 이전 판정 | 놓친 이유 |", "|---|---|---|---|---|---|"]
    cnt = {}
    for r in rs:
        for p in r.get("points") or []:
            cnt[p.get("agree")] = cnt.get(p.get("agree"), 0) + 1
            L.append(f"| {r['session']} | {str(p.get('point')).replace('|','/')} | {p.get('agree')} | {p.get('criterion')} | {p.get('earlier')} | {p.get('why_missed') or ''} |")
    L += ["", "동의 수: " + ", ".join(f"{k} {v}" for k, v in cnt.items()), "", "## 반대·부분 동의한 지적의 근거"]
    for r in rs:
        for p in r.get("points") or []:
            if p.get("agree") != "동의":
                L.append(f"- **{r['session']}** {p.get('point')} → {p.get('agree')}  \n  > {str(p.get('evidence'))[:300]}")
    L += ["", "## 기준 수정 제안"]
    for r in rs:
        for p in r.get("points") or []:
            if p.get("suggest"):
                L.append(f"- {r['session']} {p.get('criterion')}: {p.get('suggest')}")
    L += ["", "## 판정 에이전트가 여전히 문제라고 보는 것 (사람 의견에 없음)"]
    for r in rs:
        for x in r.get("judge_extra") or []:
            L.append(f"- {r['session']} {x.get('criterion')}: {x.get('problem')}")
    L += ["", "## 대화별 요약"] + [f"- {r['session']}: {r.get('summary')}" for r in rs]
    f = OUT / f"discuss_{dt.datetime.now():%m%d_%H%M}.md"
    f.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:len(L)]))
    print("\n저장:", f.relative_to(ROOT))


if __name__ == "__main__":
    sids = sys.argv[1:] or sorted(p.name for p in LIVE.iterdir() if p.is_dir() and p.name not in SKIP
                                  and (p / "conversation.json").exists()
                                  and (json.loads((p / "conversation.json").read_text(encoding="utf-8")).get("tester_note") or "").strip())
    print(f"의논할 대화 {len(sids)}건:", ", ".join(sids))
    with ThreadPoolExecutor(max_workers=4) as pool:
        rs = list(pool.map(lambda s: (lambda: discuss(s))() , sids))
    report(rs)
