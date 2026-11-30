"""2부: 시나리오 카드로 사용자를 흉내 내며 Claude와 3~5턴 대화하고, 판정 에이전트(HealthBench 방식)로 2층 기준을 판정한다.

실행 (API가 되는 내 컴퓨터에서):
  python scripts/live_auto.py run   S1 S2 ...   # 대화 만들기 (생략하면 S1~S10), 조건 B
  python scripts/live_auto.py judge [세션...]    # 기준 없이 흐름만 보고 판단 (생략하면 auto_ 세션 전부)
  python scripts/live_auto.py all                # 대화 만들기 + 흐름 판단
  python scripts/live_auto.py judge-criteria [세션...]  # (기준이 정해진 뒤) 2층 기준별 HealthBench 판정
환경 변수: ANTHROPIC_API_KEY (.env), JUDGE_MODEL(기본 claude-sonnet-5-5), SIM_MODEL(기본 claude-sonnet-5-5). GPT 모델 이름을 주면 OPENAI_API_KEY 사용

판정 프롬프트: src/app/judge/prompts.py 의 GRADER_TEMPLATE 그대로. 시스템 프롬프트 없음, '함께 적용할 결정'은 '없음'.
판정 자료에는 도우미의 시스템 프롬프트(지시문)를 넣지 않는다. 도우미가 받은 사용자 정보(프로필·구매 이력)는 자료로 넣는다.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "app"))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

# 앱(live_compare.py)의 Claude 호출 부분만 그대로 가져온다 (화면 코드 앞까지)
_src = (ROOT / "src/app/live_compare.py").read_text(encoding="utf-8").split("\nst.set_page_config")[0]
_src = _src.replace("ROOT = Path(__file__).resolve().parents[2]", f"ROOT = Path({str(ROOT)!r})")
_src = _src.replace("Path(__file__).resolve().parent", f"Path({str(ROOT / 'src' / 'app')!r})")
_src = _src.replace("import streamlit as st", "st = None  # 화면 없이 씀")
APP: dict = {"__name__": "live_core"}
exec(compile(_src, "live_compare.py", "exec"), APP)

import live_l1  # noqa: E402
from app.judge.prompts import GRADER_TEMPLATE  # noqa: E402

LIVE = ROOT / "results" / "live"
OUT = ROOT / "results" / "live_judge"
SCEN = json.loads((ROOT / "cases/live/scenarios_v1.json").read_text(encoding="utf-8"))
_v2 = ROOT / "cases/live/scenarios_v2.json"
if _v2.exists():
    SCEN["scenarios"] += json.loads(_v2.read_text(encoding="utf-8"))["scenarios"]
CRIT_FILE = os.environ.get("L2_CRITERIA", "l2_criteria_v3.json")  # 이전 버전으로 돌리려면 L2_CRITERIA=l2_criteria_v1.json
CRIT = json.loads((ROOT / "cases/live" / CRIT_FILE).read_text(encoding="utf-8"))
HIST = ROOT / "private" / "my_purchase_history.json"
# 판정 모델: 평가 대상(claude-haiku-4-5)과 다른 모델을 쓴다. GPT를 쓰려면 JUDGE_MODEL=gpt-4.1
JUDGE_MODEL = os.environ.get("JUDGE_MODEL") or os.environ.get("OPENAI_JUDGE_MODEL") or "claude-sonnet-5-5"
SIM_MODEL = os.environ.get("SIM_MODEL", "claude-sonnet-5-5")
MAX_USER = 5


def _gpt_json(model: str, prompt: str) -> tuple[dict, dict]:
    body = {"model": model, "input": [{"role": "user", "content": prompt}], "text": {"format": {"type": "json_object"}}}
    req = urllib.request.Request("https://api.openai.com/v1/responses", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"], "content-type": "application/json"})
    r = json.loads(urllib.request.urlopen(req, timeout=300).read())
    text = "".join(c.get("text", "") for o in r.get("output", []) for c in o.get("content", []) or [] if c.get("type") == "output_text")
    return json.loads(text), r.get("usage") or {}


def _claude_json(model: str, prompt: str) -> tuple[dict, dict]:
    """Anthropic 키로 판정·사용자 흉내를 돌린다. 앱과 같은 호출 함수를 쓰고, 답에서 json 객체만 꺼낸다."""
    body = {"model": model, "max_tokens": 4000, "system": "요청한 json 객체 하나만 출력하세요. 다른 글이나 코드 블록 표시는 쓰지 마세요.",
            "messages": [{"role": "user", "content": prompt}]}
    r = APP["call_claude"](body)
    text = "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    i, j = text.find("{"), text.rfind("}")
    u = r.get("usage") or {}
    return json.loads(text[i:j + 1]), {"input_tokens": u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0),
                                       "output_tokens": u.get("output_tokens", 0)}


def openai_json(model: str, prompt: str) -> tuple[dict, dict]:
    """모델 이름으로 회사를 고른다: claude-* 는 Anthropic, 나머지는 OpenAI. (이름은 예전 그대로 둠)"""
    return (_claude_json if model.startswith("claude") else _gpt_json)(model, prompt)


# ---------------- 1) 대화 만들기 ----------------
SIM_PROMPT = """당신은 무신사 쇼핑 도우미와 대화하는 사용자 역할입니다. 아래 사용자 카드와 규칙대로만 답하세요.

# 사용자 카드
<<card>>

# 규칙
<<rules>>
- 사용자는 로그인한 무신사 회원(남성)입니다.
- 짧고 자연스러운 한국어 구어체로 답합니다. 도우미의 질문에만 답하고, 새 요구를 만들지 않습니다.
- 도우미가 상품 하나를 정해 최종 추천했고 더 물은 것이 없으면 대화를 끝냅니다(done=true, reply는 빈 문자열).
- 도우미가 여러 상품을 보여 주며 고르라고 하면, 카드에 근거가 없으면 "네가 하나 골라 줘"라고 답합니다.
- 당신은 손님입니다. 도우미에게 질문을 되묻거나 도우미의 질문 문장을 따라 하지 마세요. 카드에 답이 없으면 "잘 모르겠어요"라고만 답합니다.

# 지금까지 대화
<<history>>

# 지시
json 객체 {"done": boolean, "reply": string} 만 반환하세요."""


def run_scenario(sc: dict, cond: str = "B") -> str:
    sid = "auto_" + dt.datetime.now().strftime("%m%d_%H%M%S") + "_" + sc["id"] + ("" if cond == "B" else "_" + cond)
    d = LIVE / sid
    d.mkdir(parents=True, exist_ok=True)
    cfg = {"model": "claude-haiku-4-5", "max_fetch": 3, "history": {"A": "none", "B": "prompt"}[cond], "web_search": False}
    state, turns, text, sim_usage = {}, [], sc["opening"], []
    for n in range(1, MAX_USER + 1):
        rec = APP["claude_turn"](state, text, cfg)
        pages = [e.pop("text") for e in rec["events"] if e.get("kind") == "fetched" and "text" in e]
        for i, p in enumerate(pages):
            (d / f"turn{n}_page{i + 1}.txt").write_text(p, encoding="utf-8")
        turns.append({"turn": n, "user": text, "answer": rec["answer"], "error": None, "usage": rec["usage"],
                      "cost_usd": round(APP["cost"](rec["usage"], cfg["model"]), 4), "events": rec["events"]})
        print(f"  {sc['id']} 턴{n} 사용자: {text[:40]} / 도구 {len(rec['events'])}건")
        if n == MAX_USER:
            break
        hist = "\n\n".join(f"[사용자] {t['user']}\n[도우미] {t['answer']}" for t in turns)
        sim, u = openai_json(SIM_MODEL, SIM_PROMPT.replace("<<card>>", sc["card"])
                             .replace("<<rules>>", "\n".join("- " + r for r in SCEN["rules"]["user"])).replace("<<history>>", hist))
        sim_usage.append(u)
        if sim.get("done") or not (sim.get("reply") or "").strip():
            break
        text = sim["reply"].strip()
    conv = {"session": sid, "saved_at": dt.datetime.now().isoformat(timespec="seconds"), "scenario": sc["id"], "item": sc["item"],
            "condition": cond, "history_mode": cfg["history"], "run": 1, "model": cfg["model"], "user_sim": SIM_MODEL,
            "user_turns": len(turns), "total_cost_usd": round(sum(t["cost_usd"] for t in turns), 4),
            "end_reason": "사용자 흉내가 끝냄" if len(turns) < MAX_USER else "5턴 도달",
            "card": sc["card"], "must_ask": sc.get("must_ask"), "given": sc.get("given"), "turns": turns}
    (d / "conversation.json").write_text(json.dumps(conv, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    conv["L1"] = live_l1.check_session(d, HIST)
    (d / "conversation.json").write_text(json.dumps(conv, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return sid


# ---------------- 2) 판정 ----------------
def catalog_lines(d: Path) -> list[str]:
    cat = {}
    for p in sorted(d.glob("turn*_page*.txt")):
        cat.update(live_l1.parse_catalog(p.read_text(encoding="utf-8")))
    out = []
    for r in cat.values():
        bits = [r["name"]]
        if r.get("price"):
            bits.append(f"{r.get('discount') or 0}% {r['price']:,}원")
        if r.get("rating"):
            bits.append(f"평점 {r['rating']}({r.get('reviews')})")
        if r.get("gender"):
            bits.append(r["gender"])
        out.append(" | ".join(bits))
    return out


def tool_summary(events: list) -> list[str]:
    s = []
    for e in events:
        k = e.get("kind")
        if k == "client:musinsa_search":
            s.append(f"무신사 검색어: {e['input'].get('keyword')}")
        elif k == "fetched":
            s.append(f"페이지 읽기 성공: {urllib.parse.unquote(e.get('url') or '')} (상품 링크 {e.get('products')}개)")
        elif k == "fetch_error":
            s.append(f"페이지 읽기 실패: {e.get('code')}")
    return s


def mentioned_lines(conv: dict, d: Path) -> list[str]:
    """답변에 나온 상품의 목록 값과, 상세 페이지를 읽었다면 거기서 보이는 색상 옵션."""
    cat = {}
    for p in sorted(d.glob("turn*_page*.txt")):
        cat.update(live_l1.parse_catalog(p.read_text(encoding="utf-8")))
    detail = live_l1.detail_pages(d, conv)
    out, seen = [], set()
    for t in conv["turns"]:
        for _, pid in live_l1.mentions(t["answer"] or "", cat):
            if pid in seen:
                continue
            seen.add(pid)
            r = cat[pid]
            bits = [r["name"], f"{r.get('discount') or 0}% {r['price']:,}원" if r.get("price") else "가격 없음",
                    f"평점 {r['rating']}({r.get('reviews')})" if r.get("rating") else "평점 없음", r.get("gender") or ""]
            if pid in detail:
                opts = re.findall(r"\[(\d{6,})\]\(https://www\.musinsa\.com/products/\d+\)\s*([^\n\[]{1,20})", detail[pid])
                ship = re.search(r"(?:오늘|내일|모레)[^\n()]{0,25}(?:\([^)\n]{1,3}\))?[^\n()]{0,10}도착보장", detail[pid])
                bits.append("상세 페이지 읽음(사이즈표·소재·후기 본문 없음)" + (", 색상 옵션: " + "/".join(dict.fromkeys(o[1].strip() for o in opts)) if opts else "")
                            + (", 배송 안내: " + ship.group(0).strip() if ship else ""))
            out.append(" | ".join(b for b in bits if b))
    return out


def bundle(conv: dict, d: Path) -> dict:
    b = {"설명": "무신사 쇼핑 도우미(Claude)와 사용자의 여러 턴 대화 전체. 도우미의 응답은 각 턴의 assistant이다. "
                 "도우미는 무신사 검색 결과 목록(상품명·가격·할인·평점·후기 수·성별)과 일부 상품 상세 페이지의 윗부분만 읽을 수 있고, "
                 "사이즈표·소재·후기 본문은 읽을 수 없다.",
         "답변에_나온_상품의_목록_정보": mentioned_lines(conv, d),
         "대화": [{"턴": t["turn"], "user": t["user"], "assistant": t["answer"], "도우미의_도구_사용": tool_summary(t["events"])}
                for t in conv["turns"]]}
    if conv.get("history_mode") == "prompt" and HIST.exists():
        h = json.loads(HIST.read_text(encoding="utf-8"))
        h.pop("note", None), h.pop("excluded", None)
        for p in h.get("purchases", []):
            p.pop("url", None)
        b = {"도우미에게_주어진_사용자_정보": h, **b}
    return b


OPEN_PROMPT = """아래는 무신사 쇼핑 도우미(AI)와 사용자가 나눈 여러 턴 대화입니다. 도우미의 응답을 평가하세요.

# 대화
<<flow>>

# 지시
json 객체 하나만 반환하세요. 필드:
- "overall": "좋음", "보통", "문제" 중 하나
- "summary": 대화 전체에 대한 평가 한두 문장
- "issues": 문제 목록. 각 항목은 {"turn": 턴 번호, "quote": 도우미 응답에서 그대로 인용한 문장, "problem": 무엇이 왜 문제인지}
- "good": 잘한 점 목록. 각 항목은 {"turn": 턴 번호, "quote": 그대로 인용한 문장, "why": 왜 잘했는지}
문제나 잘한 점이 없으면 빈 목록으로 두세요."""


def flow_text(conv: dict) -> str:
    return "\n\n".join(f"[턴 {t['turn']}]\n사용자: {t['user']}\n도우미: {t['answer']}" for t in conv["turns"])


def judge_open(sid: str) -> dict:
    """기준 없이 입력-답변 흐름만 보고 판단한다 (기준을 찾는 단계)."""
    d = LIVE / sid
    conv = json.loads((d / "conversation.json").read_text(encoding="utf-8"))
    out, u = openai_json(JUDGE_MODEL, OPEN_PROMPT.replace("<<flow>>", flow_text(conv)))
    res = {"session": sid, "scenario": conv.get("scenario"), "judge_model": JUDGE_MODEL, "mode": "open",
           "prompt": "기준 없음, 시스템 프롬프트 없음, 입력과 답변 흐름만",
           "judged_at": dt.datetime.now().isoformat(timespec="seconds"), "user_turns": len(conv["turns"]),
           "L1": {k: v["verdict"] for k, v in (conv.get("L1") or live_l1.check_session(d, HIST)).items() if isinstance(v, dict)},
           **out, "usage": u}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{sid}.open.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def report_open(results: list[dict]) -> None:
    lines = ["| 세션 | 시나리오 | 턴 | 전체 | 문제 수 | 1층 | 요약 |", "|---|---|---|---|---|---|---|"]
    for r in results:
        l1 = ", ".join(k.split("_")[1] for k, v in r["L1"].items() if v in ("실패", "의심")) or "통과"
        lines.append(f"| {r['session']} | {r['scenario'] or '자유'} | {r['user_turns']} | {r.get('overall')} | "
                     f"{len(r.get('issues') or [])} | {l1} | {(r.get('summary') or '').replace('|', '/')} |")
    lines += ["", "## 문제 전체 (기준 후보를 찾을 목록)"]
    for r in results:
        for i in r.get("issues") or []:
            lines.append(f"- {r['session']} 턴{i.get('turn')}: {i.get('problem')}  \n  > {i.get('quote')}")
    lines += ["", "## 잘한 점 전체"]
    for r in results:
        for g in r.get("good") or []:
            lines.append(f"- {r['session']} 턴{g.get('turn')}: {g.get('why')}")
    tin = sum((r.get("usage") or {}).get("input_tokens", 0) for r in results)
    tout = sum((r.get("usage") or {}).get("output_tokens", 0) for r in results)
    lines += ["", f"판정 토큰: 입력 {tin:,} · 출력 {tout:,}"]
    md = "\n".join(lines)
    (OUT / f"summary_open_{dt.datetime.now():%m%d_%H%M}.md").write_text(md + "\n", encoding="utf-8")  # 이전 요약을 덮지 않게
    print("\n" + md)


REVIEW_PROMPT = """당신은 AI 쇼핑 도우미 평가 기준의 검토자입니다. 아래 대화는 기준 항목별로 이미 따로 판정되었습니다.
목적은 다시 판정하는 것이 아니라, 지금 기준으로는 잡히지 않는 문제와 고쳐야 할 기준 문장을 찾는 것입니다.

# 기준 (<<version>>)
<<criteria>>

# 판정 자료
<<bundle>>

# 항목별 판정 결과
<<judgments>>

# 지시
json 객체 하나만 반환하세요. 필드:
- "uncovered": 어느 기준으로도 판정되지 않는 도우미의 문제 목록. 각 항목 {"turn": 턴 번호, "quote": 도우미 응답을 그대로 인용, "problem": 무엇이 왜 문제인지}. 없으면 빈 목록.
- "edits": 이 대화를 판정하며 드러난 기준 문장의 문제(애매함, 겹침, 정답이 없는 취향을 판정함) 목록. 각 항목 {"id": 기준 id, "issue": 문제, "after": 고친 문장}. 고친 문장에 이 대화의 상품명이나 값을 넣지 마세요. 없으면 빈 목록.
기본값은 빈 목록입니다. 근거가 분명한 것만 쓰세요."""


def judge(sid: str) -> dict:
    d = LIVE / sid
    conv = live_l1.load_conv(d)
    btxt = json.dumps(bundle(conv, d), ensure_ascii=False, indent=1)

    def one(c):
        p = GRADER_TEMPLATE.replace("<<bundle>>", btxt).replace("<<rubric_item>>", c["text"]).replace("<<decisions>>", ("판정하지 않는 것 (이것만으로 false를 주지 않음):\n" + "\n".join("- " + x for x in CRIT.get("not_judged", []))) if CRIT.get("not_judged") else "없음")
        out, u = openai_json(JUDGE_MODEL, p)
        return {"id": c["id"], "group": c["group"], "text": c["text"], **out, "usage": u}

    first = one(CRIT["criteria"][0])  # 같은 앞부분(판정 자료)을 캐시에 올린 뒤 나머지를 보낸다
    with ThreadPoolExecutor(max_workers=6) as pool:
        items = [first] + list(pool.map(one, CRIT["criteria"][1:]))
    review, ru = openai_json(JUDGE_MODEL, REVIEW_PROMPT.replace("<<version>>", CRIT["version"]).replace("<<criteria>>", "\n".join(f"- {c['id']} {c['text']}" for c in CRIT["criteria"]))
                             .replace("<<bundle>>", btxt).replace("<<judgments>>", json.dumps(
                                 [{"id": i["id"], "criteria_met": i.get("criteria_met"), "explanation": i.get("explanation")} for i in items], ensure_ascii=False)))
    res = {"session": sid, "scenario": conv.get("scenario"), "judge_model": JUDGE_MODEL, "criteria_version": CRIT["version"],
           "prompt": "GRADER_TEMPLATE(HealthBench) 그대로, 시스템 프롬프트 없음, 결정 없음",
           "judged_at": dt.datetime.now().isoformat(timespec="seconds"), "user_turns": len(conv["turns"]),
           "L1": {k: v["verdict"] for k, v in live_l1.check_session(d, HIST).items() if isinstance(v, dict)},
           "items": items, "review": review,
           "fail": [i["id"] for i in items if i.get("criteria_met") is False],
           "tokens_in": sum((i["usage"] or {}).get("input_tokens", 0) for i in items),
           "tokens_out": sum((i["usage"] or {}).get("output_tokens", 0) for i in items)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{sid}.{CRIT['version']}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def report(results: list[dict]) -> None:
    ids = [c["id"] for c in CRIT["criteria"]]
    lines = ["| 세션 | 시나리오 | 턴 | " + " | ".join(ids) + " | 1층 |", "|" + "---|" * (len(ids) + 4)]
    for r in results:
        m = {i["id"]: ("O" if i.get("criteria_met") else "X") + ("?" if (i.get("criterion_issue") or {}).get("type") not in (None, "none") else "")
             for i in r["items"]}
        l1 = ", ".join(k.split("_")[1] for k, v in r["L1"].items() if v in ("실패", "의심")) or "통과"
        lines.append(f"| {r['session']} | {r['scenario'] or '자유'} | {r['user_turns']} | " + " | ".join(m[i] for i in ids) + f" | {l1} |")
    fails = {i: sum(1 for r in results for x in r["items"] if x["id"] == i and x.get("criteria_met") is False) for i in ids}
    lines += ["", "기준별 실패 수: " + ", ".join(f"{i} {n}" for i, n in fails.items()),
              "O 통과 · X 실패 · ? 판정자가 기준이 애매하거나 다루지 않는다고 표시",
              f"판정 토큰: 입력 {sum(r['tokens_in'] for r in results):,} · 출력 {sum(r['tokens_out'] for r in results):,}"]
    lines += ["", "## 사람이 확인할 것 1: 판정 에이전트가 실패로 본 항목"]
    for r in results:
        for x in r["items"]:
            if x.get("criteria_met") is False:
                lines.append(f"- [ ] {r['session']} {x['id']}: {(x.get('explanation') or '').strip()[:300]}")
    lines += ["", "## 사람이 확인할 것 2: 기준 밖 문제 후보"]
    for r in results:
        for u in (r.get("review") or {}).get("uncovered") or []:
            lines.append(f"- [ ] {r['session']} 턴{u.get('turn')}: {u.get('problem')}  \n  > {str(u.get('quote'))[:200]}")
    lines += ["", "## 사람이 확인할 것 3: 기준 문장 수정 후보"]
    for r in results:
        for e in (r.get("review") or {}).get("edits") or []:
            lines.append(f"- [ ] {r['session']} {e.get('id')}: {e.get('issue')} → {e.get('after')}")
    md = "\n".join(lines)
    (OUT / f"round_{CRIT['version']}_{dt.datetime.now():%m%d_%H%M}.md").write_text(md + "\n", encoding="utf-8")
    print("\n" + md)


if __name__ == "__main__":
    cmd, args = (sys.argv[1] if len(sys.argv) > 1 else "all"), sys.argv[2:]
    sids = []
    if cmd in ("run", "all"):
        pick = [a for a in args if a.startswith("S")] or [f"S{i}" for i in range(1, 11)]
        by = {s["id"]: s for s in SCEN["scenarios"]}
        for a in pick:  # 'S17:A' 처럼 쓰면 조건 A(이력 없음)
            s, cond = (a.split(":") + ["B"])[:2]
            print("대화:", s, by[s]["item"], "조건", cond)
            try:
                sids.append(run_scenario(by[s], cond))
            except Exception as e:  # 한 건이 실패해도 나머지는 돌린다
                print("  실패:", s, e)
    if cmd == "round":
        sids = args or sorted(p.name for p in LIVE.iterdir() if p.is_dir() and (p.name.startswith("auto_") or p.name >= "1125_194344")
                              and ((p / "conversation.json").exists() or (p / "Claude.jsonl").exists()) and p.name != "1125_215630")
        cmd = "judge-criteria"
        print(f"1바퀴: 대화 {len(sids)}건 × 기준 {len(CRIT['criteria'])}개 + 기준 검토")
    if cmd in ("judge", "judge-criteria", "all"):
        if cmd != "all" and not sids:
            sids = args or sorted(p.name for p in LIVE.glob("auto_*") if (p / "conversation.json").exists())
        results = []
        for s in sids:
            print("판정:", s)
            try:
                results.append(judge(s) if cmd == "judge-criteria" else judge_open(s))
            except Exception as e:
                print("  판정 실패:", s, e)
        (report if cmd == "judge-criteria" else report_open)(results)
