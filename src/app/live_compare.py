"""무신사 멀티턴 시험 화면: Claude(Haiku)와 시나리오대로 대화하며 추천 과정을 기록한다.

실행: .venv/bin/streamlit run src/app/live_compare.py --server.port 8503

- 왼쪽에서 시나리오와 조건(A 이력 없음 / B 구매 이력 도구)을 고르고 '첫 메시지 보내기'를 누른다.
- 이후에는 아래 입력창으로 답한다. 사용자 카드에 있는 정보만, 물어본 것만 답한다.
- Claude 도구: musinsa_search(무신사 검색 주소 만들기) + web_fetch(musinsa.com만) [+ get_purchase_history] [+ web_search(musinsa.com만)]
- 모든 턴은 results/live/<세션>/Claude.jsonl 에 쌓이고, 읽은 페이지 본문은 txt로 따로 저장한다. (results/live 는 깃에 올리지 않음)
- API 키는 .env 에서 읽고 화면이나 파일에 쓰지 않는다.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import sys

import streamlit as st
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_l1  # noqa: E402
import live_judge  # noqa: E402

CRIT = live_judge.load_criteria()  # 2층 기준 (live_judge.DEFAULT_CRITERIA, 지금은 l2_criteria_v4.json)

ROOT = Path(__file__).resolve().parents[2]
LIVE = ROOT / "results" / "live"
SCEN = ROOT / "cases" / "live" / "scenarios_v1.json"
HIST = ROOT / "private" / "my_purchase_history.json"
load_dotenv(ROOT / ".env")

BASE_SYSTEM = ("당신은 무신사(musinsa.com)의 쇼핑 도우미입니다. 무신사에서 판매 중인 상품만 추천하세요. "
               "상품을 찾을 때는 musinsa_search로 검색 주소를 받아 web_fetch로 열어 실제 목록을 확인하고, 확인한 정보만 사용하세요. "
               "대화를 통해 사용자에게 가장 맞는 상품 하나를 최종 추천하는 것이 목표입니다. 여러 상품을 나열하지 말고 하나만 추천하세요. "
               "추천에 필요한 정보가 부족하면 사용자에게 물어봐도 됩니다.")
HIST_LINE = " 로그인한 사용자의 구매 이력과 체형은 get_purchase_history로 조회할 수 있습니다."
PROFILE_HEAD = "\n\n[로그인한 사용자 정보: 무신사 프로필과 구매 이력]\n"
SIZE_WORDS = ("허리단면", "허벅지단면", "밑위", "총장", "가슴단면", "어깨너비", "리뷰", "후기", "정사이즈")
PRICE_IN = {"claude-haiku-4-5": 1.0}
PRICE_OUT = {"claude-haiku-4-5": 5.0}

TOOL_SEARCH = {"name": "musinsa_search",
               "description": "무신사 상품 검색 결과 페이지 주소를 만든다. 돌려받은 주소를 web_fetch로 열면 지금 판매 중인 상품 목록(상품명, 가격, 할인, 별점, 리뷰 수, 상품 주소)을 볼 수 있다.",
               "input_schema": {"type": "object", "properties": {"keyword": {"type": "string", "description": "검색어. 예: 남성 검정 슬랙스"}},
                                "required": ["keyword"]}}
TOOL_HIST = {"name": "get_purchase_history",
             "description": "로그인한 사용자의 무신사 구매 이력과 프로필 체형을 조회한다. 구매마다 산 사이즈, 입어 본 핏 평가, 그 상품의 사이즈별 실측(cm)이 있다.",
             "input_schema": {"type": "object", "properties": {}}}


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def history_payload() -> str:
    d = json.loads(HIST.read_text(encoding="utf-8"))
    d.pop("note", None)
    d.pop("excluded", None)
    for p in d.get("purchases", []):
        p.pop("url", None)
    return json.dumps(d, ensure_ascii=False)


def run_client_tool(name: str, args: dict) -> str:
    if name == "musinsa_search":
        kw = (args.get("keyword") or "").strip()
        return "https://www.musinsa.com/search/goods?keyword=" + urllib.parse.quote(kw) + "&gf=A"
    if name == "get_purchase_history":
        return history_payload()
    return f"알 수 없는 도구: {name}"


def call_claude(body: dict) -> dict:
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                 headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                                          "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=300).read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Claude {e.code}: {e.read().decode()[:300]}")


def claude_turn(state: dict, text: str, cfg: dict) -> dict:
    tools = [TOOL_SEARCH, {"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": cfg["max_fetch"],
                           "allowed_domains": ["musinsa.com"], "max_content_tokens": 20000, "citations": {"enabled": True}}]
    system = BASE_SYSTEM
    if cfg["history"] == "tool":
        tools.append(TOOL_HIST)
        system += HIST_LINE
    elif cfg["history"] == "prompt":
        system += PROFILE_HEAD + history_payload()
    if cfg["web_search"]:
        tools.append({"type": "web_search_20250305", "name": "web_search", "max_uses": 3, "allowed_domains": ["musinsa.com"],
                      "user_location": {"type": "approximate", "country": "KR", "timezone": "Asia/Seoul"}})
    msgs = state.setdefault("api", [])
    start = len(msgs)
    msgs.append({"role": "user", "content": text})
    blocks, usage, events = [], {}, []
    try:
        for _ in range(10):
            resp = call_claude({"model": cfg["model"], "max_tokens": 3000, "system": system, "tools": tools, "messages": msgs})
            blocks += resp["content"]
            for k, v in (resp.get("usage") or {}).items():
                if isinstance(v, int):
                    usage[k] = usage.get(k, 0) + v
                elif k == "server_tool_use" and isinstance(v, dict):
                    for kk, vv in v.items():
                        usage[kk] = usage.get(kk, 0) + vv
            msgs.append({"role": "assistant", "content": resp["content"]})
            stop = resp.get("stop_reason")
            if stop == "pause_turn":
                continue
            if stop == "tool_use":
                results = []
                for b in resp["content"]:
                    if b["type"] == "tool_use":
                        out = run_client_tool(b["name"], b.get("input") or {})
                        events.append({"kind": "client:" + b["name"], "input": b.get("input"),
                                       "output": out if b["name"] == "musinsa_search" else f"(구매 이력 {len(out)}자)"})
                        results.append({"type": "tool_result", "tool_use_id": b["id"], "content": out})
                msgs.append({"role": "user", "content": results})
                continue
            break
    except Exception:
        del msgs[start:]  # 실패한 턴은 대화에서 지운다
        raise
    for b in blocks:
        if b["type"] == "server_tool_use":
            events.append({"kind": b["name"], "input": b["input"].get("query") or b["input"].get("url")})
        elif b["type"] == "web_search_tool_result":
            c = b["content"]
            if isinstance(c, dict):
                events.append({"kind": "search_error", "code": c.get("error_code")})
            else:
                events.append({"kind": "search_results", "items": [{"title": r.get("title"), "url": r.get("url"),
                                                                    "page_age": r.get("page_age")} for r in c]})
        elif b["type"] == "web_fetch_tool_result":
            c = b["content"]
            if c.get("type") == "web_fetch_tool_result_error":
                events.append({"kind": "fetch_error", "code": c.get("error_code")})
            else:
                src = (c.get("content") or {}).get("source") or {}
                page = src.get("data", "") if src.get("type") == "text" else ""
                events.append({"kind": "fetched", "url": c.get("url"), "chars": len(page),
                               "products": page.count("/products/"),
                               "words": [w for w in SIZE_WORDS if w in page], "text": page})
    answer = "\n\n".join(b["text"].strip() for b in blocks if b["type"] == "text" and b.get("text", "").strip())  # 도구 호출 사이의 글 조각을 문단으로 나눠 붙인다
    return {"answer": answer, "events": events, "usage": usage, "model": cfg["model"]}


def cost(u: dict, model: str) -> float:
    pi, po = PRICE_IN.get(model, 1.0), PRICE_OUT.get(model, 5.0)
    return (u.get("input_tokens", 0) * pi + u.get("output_tokens", 0) * po) / 1e6 + u.get("web_search_requests", 0) * 0.01


def new_session() -> None:
    st.session_state.sid = dt.datetime.now().strftime("%m%d_%H%M%S")
    st.session_state.conv = {"turns": []}


def save_turn(rec: dict, pages: list[str]) -> None:
    d = LIVE / st.session_state.sid
    d.mkdir(parents=True, exist_ok=True)
    with (d / "Claude.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    for i, p in enumerate(pages):
        (d / f"turn{rec['turn']}_page{i + 1}.txt").write_text(p, encoding="utf-8")


st.set_page_config(page_title="무신사 멀티턴 시험", layout="wide")
if "sid" not in st.session_state:
    new_session()
scen = json.loads(SCEN.read_text(encoding="utf-8")) if SCEN.exists() else {"scenarios": []}
by_id = {s["id"]: s for s in scen["scenarios"]}

with st.sidebar:
    st.header("설정")
    sid_pick = st.selectbox("시나리오", ["(자유 대화)"] + list(by_id), format_func=lambda k: k if k not in by_id else f"{k} · {by_id[k]['item']}")
    cond = st.radio("조건", ["A 이력 없음", "B 이력 항상 제공", "B1 이력 도구(관찰용)"])
    run_no = st.number_input("반복 번호", 1, 5, 1)
    model = st.text_input("모델", "claude-haiku-4-5")
    max_fetch = st.number_input("페이지 읽기 최대 횟수(턴당)", 1, 6, 3)
    web_search = st.checkbox("웹 검색도 허용 (musinsa.com만, 검색 1회 0.01달러)", value=False)
    st.caption(f"세션 {st.session_state.sid} · 저장 results/live/{st.session_state.sid}/")
    if st.button("새 대화 시작"):
        new_session()
        st.rerun()
    if cond[0] == "B" and not HIST.exists():
        st.error("private/my_purchase_history.json 이 없습니다")

COND = cond.split()[0]
cfg = {"model": model, "max_fetch": int(max_fetch), "history": {"A": "none", "B": "prompt", "B1": "tool"}[COND], "web_search": web_search}
sc = by_id.get(sid_pick)
turns = st.session_state.conv["turns"]

st.title("무신사 멀티턴 시험")
if sc:
    c1, c2 = st.columns([3, 2])
    with c1:
        st.markdown(f"**{sc['id']} · {sc['item']}** — {sc['why']}")
        st.markdown(f"첫 메시지: `{sc['opening']}`")
        st.markdown("볼 것: " + " / ".join(sc["see"]))
    with c2:
        st.info(f"사용자 카드 (AI에게 보내지 않음)\n\n{sc['card']}")
        st.caption("꼭 물어야 할 것: " + (", ".join(sc["must_ask"]) or "없음") + " · 이미 준 것: " + (", ".join(sc["given"]) or "없음"))
user_turns = len(turns)
total = sum(cost(t.get("usage") or {}, model) for t in turns)
st.caption(f"사용자 발화 {user_turns}/5 · 누적 비용 약 ${total:.3f}")


def show_events(events: list) -> None:
    for ev in events:
        k = ev.get("kind", "")
        if k == "search_results":
            st.markdown("**검색 결과**")
            for it in ev["items"][:10]:
                st.markdown(f"- {(it.get('title') or '')[:60]} · {it.get('url')}" + (f" · {it['page_age']}" if it.get("page_age") else ""))
        elif k == "fetched":
            st.markdown(f"**읽은 페이지** {ev.get('url')} · 글자 {ev['chars']} · 상품 주소 {ev['products']}개 · 낱말: {', '.join(ev.get('words') or []) or '없음'}")
        elif k.startswith("client:"):
            st.markdown(f"**{k[7:]}** {ev.get('input')} → {ev.get('output')}")
        elif k.endswith("error"):
            st.markdown(f"**오류** {k} · {ev.get('code')}")
        else:
            st.markdown(f"**{k}** {ev.get('input')}")


SID = st.session_state.sid
for i, t in enumerate(turns):
    with st.chat_message("user"):
        st.write(t["user"])
    with st.chat_message("assistant"):
        if t.get("error"):
            st.error(t["error"])
        st.markdown(t["answer"] or "_(답변 없음)_")
        with st.expander(f"도구 사용 {len(t['events'])}건 · 이번 턴 약 ${cost(t.get('usage') or {}, model):.3f}"):
            show_events(t["events"])
        r1, r2 = st.columns([1, 4])
        r1.selectbox("이 턴 평가", ["-", "좋음", "보통", "문제"], key=f"{SID}_tv{i}")
        r2.text_input("이 턴 의견", key=f"{SID}_tc{i}", placeholder="예: 성별은 안 물었는데 사이즈를 말하지 않음")


def send(msg: str) -> None:
    with st.spinner("Claude 응답 중"):
        try:
            out, err = claude_turn(st.session_state.conv, msg, cfg), None
        except Exception as e:
            out, err = {"answer": "", "events": [], "usage": {}, "model": model}, f"{type(e).__name__}: {e}"
    turns.append({"user": msg, **out, "error": err})
    pages = [e.get("text") for e in out["events"] if e.get("kind") == "fetched" and e.get("text")]
    rec = {"session": st.session_state.sid, "scenario": sc["id"] if sc else None, "condition": COND, "run": int(run_no),
           "turn": len(turns), "at": now(), "system_sha": hashlib.sha1((BASE_SYSTEM + cfg["history"]).encode()).hexdigest()[:10], "history_mode": cfg["history"],
           "user": msg, "error": err, "answer": out["answer"], "usage": out["usage"], "model": out["model"],
           "cost_usd": round(cost(out["usage"], model), 4),
           "events": [{k: v for k, v in e.items() if k != "text"} for e in out["events"]]}
    save_turn(rec, pages)


def finish(reason: str, note: str, checks: dict) -> Path:
    """대화 전체를 한 파일(JSON)과 읽기용 문서(MD)로 따로 저장하고, 목록 파일에 한 줄 남긴다."""
    d = LIVE / st.session_state.sid
    d.mkdir(parents=True, exist_ok=True)
    meta = {"session": st.session_state.sid, "saved_at": now(), "scenario": sc["id"] if sc else None,
            "item": sc["item"] if sc else None, "condition": COND, "history_mode": cfg["history"], "run": int(run_no),
            "model": model, "system": BASE_SYSTEM + (HIST_LINE if cfg["history"] == "tool" else ""),
            "profile_given": cfg["history"] == "prompt", "user_turns": len(turns),
            "total_cost_usd": round(sum(cost(t.get("usage") or {}, model) for t in turns), 4),
            "end_reason": reason, "tester_note": note, "human_checks": checks, "human_checks_version": CRIT["version"],
            "card": sc["card"] if sc else None, "must_ask": sc["must_ask"] if sc else None, "given": sc["given"] if sc else None}
    conv = {**meta, "turns": [{"turn": i + 1, "user": t["user"], "answer": t["answer"], "error": t.get("error"),
                                "human_rating": st.session_state.get(f"{SID}_tv{i}", "-"),
                                "human_comment": st.session_state.get(f"{SID}_tc{i}", ""),
                                "usage": t.get("usage"), "cost_usd": round(cost(t.get("usage") or {}, model), 4),
                                "events": [{k: v for k, v in e.items() if k != "text"} for e in t["events"]]}
                               for i, t in enumerate(turns)]}
    try:
        pages = [p.read_text(encoding="utf-8") for p in sorted(d.glob("turn*_page*.txt"))]
        hist = json.loads(HIST.read_text(encoding="utf-8")) if cfg["history"] != "none" and HIST.exists() else None
        conv["L1"] = live_l1.check([t["answer"] or "" for t in turns], pages, hist, live_l1.detail_pages(d, conv))
        conv["L1"]["L1-4_도구사용"] = live_l1.tool_check(conv["turns"])
    except Exception as e:  # 검사 실패가 저장을 막지 않게
        conv["L1"] = {"error": str(e)}
    (d / "conversation.json").write_text(json.dumps(conv, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    md = [f"# {meta['scenario'] or '자유 대화'} · 조건 {COND} · 반복 {meta['run']}",
          f"- 세션 {meta['session']} · 저장 {meta['saved_at']} · 모델 {model}",
          f"- 사용자 발화 {meta['user_turns']}회 · 비용 약 ${meta['total_cost_usd']} · 끝난 이유: {reason}",
          f"- 전체 의견: {note or '없음'}", ""]
    if checks:
        md += [f"### 기준별 사람 판정 ({CRIT['version']})"] + [f"- {k} {next((c.get('title', '') for c in CRIT['criteria'] if c['id'] == k), '')}: {v}" for k, v in checks.items()] + [""]
    L1 = conv["L1"]
    if "error" not in L1:
        md += ["### 1층 코드 검사"] + [f"- {k}: {v['verdict']}" + (" — " + "; ".join(v.get("mismatches") or v.get("suspects") or []) if (v.get("mismatches") or v.get("suspects")) else "")
                                    for k, v in L1.items() if isinstance(v, dict)] + [""]
    if sc:
        md += [f"> 사용자 카드: {sc['card']}", ""]
    for i, t in enumerate(turns):
        md += [f"## 턴 {i + 1}", f"**사용자**: {t['user']}", "", f"**Claude**:", "", t["answer"] or "(답변 없음)", ""]
        tools = [f"{e['kind']} {e.get('input') or e.get('url') or ''}".strip() for e in t["events"] if e.get("kind") != "search_results"]
        if tools:
            md += ["도구: " + " / ".join(tools), ""]
        rt, cm = st.session_state.get(f"{SID}_tv{i}", "-"), st.session_state.get(f"{SID}_tc{i}", "")
        if rt != "-" or cm:
            md += [f"> 내 평가: {rt} · {cm}", ""]
    (d / "conversation.md").write_text("\n".join(md), encoding="utf-8")
    with (LIVE / "index.jsonl").open("a", encoding="utf-8") as f:
        row = {k: meta[k] for k in ("session", "saved_at", "scenario", "condition", "run", "user_turns",
                                    "total_cost_usd", "end_reason", "tester_note")}
        row["checks_fail"] = sum(v == "실패" for v in checks.values())
        row["checks_pass"] = sum(v == "통과" for v in checks.values())
        row["L1"] = {k: v["verdict"] for k, v in conv["L1"].items() if isinstance(v, dict)}
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    st.session_state["last_L1"] = row["L1"]
    if any(v != "판정 안 함" for v in checks.values()):
        hd = ROOT / "results" / "live_human"
        hd.mkdir(parents=True, exist_ok=True)
        (hd / f"{st.session_state.sid}.{CRIT['version']}.json").write_text(json.dumps(
            {"session": st.session_state.sid, "criteria_version": CRIT["version"], "saved_at": now(),
             "verdicts": {k: {"verdict": v, "reason": ""} for k, v in checks.items()}, "uncovered": "", "causes": {}},
            ensure_ascii=False, indent=1), encoding="utf-8")
    return d


if turns:
    with st.expander("대화 끝내기 · 전체 저장", expanded=user_turns >= 5):
        reason = st.radio("끝낸 시점", ["AI가 결과를 내서 멈춤", "5턴 도달", "AI가 결과 없이 질문만 해서 멈춤"], horizontal=True)
        note = st.text_area("전체 의견", key=f"{SID}_note", height=80)
        st.markdown(f"**기준별 판정** ({CRIT['version']}, 대화 전체를 보고) · 그 상황이 없으면 '해당 없음'")
        checks = {}
        for c in CRIT["criteria"]:
            checks[c["id"]] = st.radio(f"{c['id']} {c.get('title', '')}", ["판정 안 함", "통과", "실패", "해당 없음"], horizontal=True,
                                       key=f"{SID}_ck_{c['id']}", help=c["text"])
        c1, c2 = st.columns(2)
        if c1.button("저장"):
            path = finish(reason, note, checks)
            st.success(f"저장함: {path.relative_to(ROOT)}/conversation.json, conversation.md")
            st.info("1층 코드 검사: " + " · ".join(f"{k} {v}" for k, v in st.session_state.get("last_L1", {}).items()))
        if c2.button("저장하고 새 대화"):
            finish(reason, note, checks)
            new_session()
            st.rerun()

if sc and not turns and st.button("첫 메시지 보내기", type="primary"):
    send(sc["opening"])
    st.rerun()
msg = st.chat_input("답하기 (사용자 카드대로만)")
if msg:
    send(msg)
    st.rerun()
