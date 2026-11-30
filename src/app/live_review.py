"""2부 저장된 대화를 기준(l2_criteria_*.json)으로 판정하고, 판정 에이전트와 비교한 뒤 기준을 고치는 화면.

실행: streamlit run src/app/live_review.py
순서: ① 대화 고르기 → ② 내가 기준별로 판정·저장 → ③ (저장 뒤에만) 판정 에이전트 결과 보기·갈린 이유 적기 → ④ 기준 고치기 탭에서 새 버전 저장
규칙: 판정 에이전트 결과는 내가 저장하기 전에는 보이지 않는다. 기준 파일은 덮어쓰지 않고 새 버전으로만 저장한다.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_judge as J  # noqa: E402
import live_l1  # noqa: E402

load_dotenv(J.ROOT / ".env")
HUMAN = J.ROOT / "results" / "live_human"
PROPOSALS = J.CASES / "criteria_proposals.jsonl"
VERDICTS = ["판정 안 함", "통과", "실패", "해당 없음"]
CAUSES = ["(고르기)", "기준 문장이 애매함", "기준에 없는 내용", "판정 에이전트 실수", "다시 보니 에이전트가 맞음", "판정 자료에 없는 정보"]

st.set_page_config(page_title="2부 기준 판정", layout="wide")


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def sessions() -> list[str]:
    return sorted((p.name for p in J.LIVE.iterdir() if p.is_dir() and ((p / "conversation.json").exists() or (p / "Claude.jsonl").exists())
                   and (p.name.startswith("auto_") or p.name >= "1125_194344")), reverse=True)


def human_file(sid: str, ver: str) -> Path:
    return HUMAN / f"{sid}.{ver}.json"


def load_human(sid: str, ver: str) -> dict | None:
    f = human_file(sid, ver)
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def append_proposal(row: dict) -> None:
    with PROPOSALS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def proposals(ver: str) -> list[dict]:
    if not PROPOSALS.exists():
        return []
    rows = [json.loads(l) for l in PROPOSALS.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [r for r in rows if r.get("criteria_version") == ver]


# ---------------- 사이드바 ----------------
with st.sidebar:
    st.header("설정")
    files = J.criteria_files()
    cfile = st.selectbox("기준 파일", files, index=files.index(J.DEFAULT_CRITERIA) if J.DEFAULT_CRITERIA in files else len(files) - 1)
    crit = J.load_criteria(cfile)
    VER = crit["version"]
    model = st.text_input("판정 모델", os.environ.get("JUDGE_MODEL", "gpt-4.1-mini"),
                          help="claude-* 는 Anthropic 키, 그 밖(gpt-*)은 OpenAI 키를 씁니다. 평가 대상(claude-haiku-4-5)은 쓰지 마세요.")
    ss = sessions()
    done = {s for s in ss if human_file(s, VER).exists()}
    first_msg = {}
    for s in ss:
        try:
            first_msg[s] = live_l1.load_conv(J.LIVE / s)["turns"][0]["user"][:24]
        except Exception:
            first_msg[s] = ""
    st.caption(f"{VER} 기준으로 내가 판정한 대화: {len(done)}/{len(ss)}")
    sid = st.selectbox("대화", ss, format_func=lambda s: ("✓ " if s in done else "") + f"{s} · {first_msg.get(s, '')}")

tab_judge, tab_crit = st.tabs(["대화 판정", "기준 고치기"])

# ---------------- 대화 판정 ----------------
with tab_judge:
    d = J.LIVE / sid
    conv = live_l1.load_conv(d)
    st.subheader(f"{sid} · {conv.get('scenario') or '자유 대화'} · 조건 {conv.get('condition') or '-'}")
    if conv.get("card"):
        st.caption("사용자 카드: " + conv["card"])
    if conv.get("tester_note"):
        st.info("저장할 때 남긴 내 의견: " + conv["tester_note"])
    for t in conv["turns"]:
        with st.chat_message("user"):
            st.write(t["user"])
        with st.chat_message("assistant"):
            st.markdown(t.get("answer") or "(답변 없음)")
            tools = J.tool_summary(t.get("events") or [])
            if tools:
                with st.expander(f"도구 사용 {len(tools)}건"):
                    st.write("\n".join("- " + x for x in tools))
    with st.expander("판정 자료: 답변에 나온 상품의 목록 정보 (도우미가 읽은 값)"):
        for x in J.mentioned_lines(conv, d) or ["(맞춘 상품 없음)"]:
            st.write("- " + x)
    l1 = live_l1.check_session(d, J.HIST)
    st.markdown("**1층 코드 검사**: " + " · ".join(f"{k.split('_', 1)[1]} {v['verdict']}" for k, v in l1.items() if isinstance(v, dict)))
    for k, v in l1.items():
        if isinstance(v, dict) and (v.get("mismatches") or v.get("suspects")):
            st.caption(f"{k}: " + "; ".join(v.get("mismatches") or v.get("suspects")))

    st.divider()
    st.markdown(f"### ② 내 판정 ({VER})")
    prev = load_human(sid, VER) or {}
    pv = prev.get("verdicts", {})
    with st.form(f"human_{sid}_{VER}"):
        hv, hr, hfix = {}, {}, {}
        for c in crit["criteria"]:
            st.markdown(f"**{c['id']} {c.get('title', '')}**")
            st.caption(c["text"])
            cols = st.columns([2, 3])
            old = pv.get(c["id"], {})
            hv[c["id"]] = cols[0].radio("판정", VERDICTS, index=VERDICTS.index(old.get("verdict", "판정 안 함")), horizontal=True,
                                        key=f"v_{sid}_{VER}_{c['id']}", label_visibility="collapsed")
            hr[c["id"]] = cols[1].text_input("이유", old.get("reason", ""), key=f"r_{sid}_{VER}_{c['id']}", placeholder="실패면 이유 한 줄")
            hfix[c["id"]] = st.text_input("이 기준 문장이 부족하면 고칠 문장", "", key=f"f_{sid}_{VER}_{c['id']}",
                                          placeholder="비워 두면 그대로")
        extra = st.text_area("기준에 없는데 문제인 것", prev.get("uncovered", ""), key=f"x_{sid}_{VER}")
        saved = st.form_submit_button("내 판정 저장", type="primary")
    if saved:
        HUMAN.mkdir(parents=True, exist_ok=True)
        row = {"session": sid, "criteria_version": VER, "saved_at": now(),
               "verdicts": {k: {"verdict": hv[k], "reason": hr[k]} for k in hv}, "uncovered": extra,
               "causes": prev.get("causes", {})}
        human_file(sid, VER).write_text(json.dumps(row, ensure_ascii=False, indent=1), encoding="utf-8")
        for k, txt in hfix.items():
            if txt.strip():
                append_proposal({"at": now(), "criteria_version": VER, "id": k, "after": txt.strip(), "session": sid, "from": "사람 판정"})
        if extra.strip():
            append_proposal({"at": now(), "criteria_version": VER, "id": "새 기준", "after": extra.strip(), "session": sid, "from": "기준 밖 문제"})
        st.success("저장함. 아래에서 판정 에이전트 결과를 볼 수 있어요.")
        st.rerun()

    st.divider()
    st.markdown("### ③ 판정 에이전트와 비교")
    human = load_human(sid, VER)
    if not human:
        st.warning("내 판정을 저장하면 판정 에이전트 결과가 보입니다. (먼저 보면 내 판정이 따라갈 수 있어서 가립니다)")
    else:
        jr = J.saved_judgment(sid, VER)
        c1, c2 = st.columns([1, 3])
        if c1.button("판정 에이전트로 판정" if not jr else "다시 판정", help=f"{model} · 기준 {len(crit['criteria'])}개를 하나씩 판정"):
            with st.spinner("판정 중..."):
                try:
                    jr = J.judge(sid, crit, model)
                except Exception as e:
                    st.error(f"판정 실패: {e}")
        if jr:
            c2.caption(f"판정 모델 {jr.get('judge_model')} · 기준 {jr.get('criteria_version')}")
            hv = {k: v["verdict"] for k, v in human["verdicts"].items()}
            items = {x["id"]: x for x in jr["items"]}
            agree = disagree = 0
            causes = dict(human.get("causes") or {})
            new_fix = {}
            for c in crit["criteria"]:
                x = items.get(c["id"])
                if not x:
                    continue
                jv = "통과" if x.get("criteria_met") else "실패"
                h = hv.get(c["id"], "판정 안 함")
                same = (h == jv) or (h == "해당 없음" and jv == "통과")
                if h != "판정 안 함":
                    agree, disagree = agree + same, disagree + (not same)
                mark = "✅" if same else ("⚠️" if h != "판정 안 함" else "·")
                with st.expander(f"{mark} {c['id']} {c.get('title', '')} — 나: {h} / 에이전트: {jv}", expanded=not same and h != "판정 안 함"):
                    st.write(x.get("explanation"))
                    if x.get("data_quotes"):
                        st.caption("인용: " + " / ".join(map(str, x["data_quotes"]))[:500])
                    if not same and h != "판정 안 함":
                        old = causes.get(c["id"], {})
                        cause = st.selectbox("갈린 이유", CAUSES, index=CAUSES.index(old.get("cause", CAUSES[0])) if old.get("cause") in CAUSES else 0,
                                             key=f"c_{sid}_{VER}_{c['id']}")
                        fix = st.text_input("기준을 고친다면", old.get("fix", ""), key=f"cf_{sid}_{VER}_{c['id']}")
                        causes[c["id"]] = {"cause": cause, "fix": fix, "human": h, "judge": jv}
                        if fix.strip() and fix.strip() != old.get("fix", ""):
                            new_fix[c["id"]] = fix.strip()
            n = agree + disagree
            st.metric("기준별 일치", f"{agree}/{n}" if n else "-")
            if st.button("갈린 이유 저장"):
                human["causes"] = causes
                human_file(sid, VER).write_text(json.dumps(human, ensure_ascii=False, indent=1), encoding="utf-8")
                for k, txt in new_fix.items():
                    append_proposal({"at": now(), "criteria_version": VER, "id": k, "after": txt, "session": sid,
                                     "from": "판정 비교", "cause": causes[k]["cause"]})
                st.success("저장함")

# ---------------- 기준 고치기 ----------------
with tab_crit:
    st.markdown(f"### 지금 기준: {VER} ({len(crit['criteria'])}개)")
    # 갈린 기준 모아 보기
    stats = {}
    for f in HUMAN.glob(f"*.{VER}.json") if HUMAN.exists() else []:
        h = json.loads(f.read_text(encoding="utf-8"))
        for k, v in (h.get("causes") or {}).items():
            stats.setdefault(k, {}).setdefault(v.get("cause"), 0)
            stats[k][v.get("cause")] += 1
    if stats:
        st.markdown("**사람과 판정 에이전트가 갈린 기준**")
        st.table([{"기준": k, **v} for k, v in sorted(stats.items())])
    props = proposals(VER)
    by = {}
    for p in props:
        by.setdefault(p["id"], []).append(p)
    st.caption("판정 화면에서 적은 수정 제안이 기준마다 아래에 보입니다. 문장을 고친 뒤 새 버전으로 저장하세요. 지금 파일은 덮어쓰지 않습니다.")
    edited, reasons = {}, {}
    for c in crit["criteria"]:
        with st.expander(f"{c['id']} {c.get('title', '')}" + (f" · 제안 {len(by.get(c['id'], []))}건" if by.get(c["id"]) else "")):
            for p in by.get(c["id"], []):
                st.caption(f"[{p.get('from')}{' · ' + p['cause'] if p.get('cause') else ''}] {p['session']}: {p['after']}")
            edited[c["id"]] = st.text_area("기준 문장", c["text"], key=f"e_{VER}_{c['id']}", height=110)
            reasons[c["id"]] = st.text_input("고친 이유", "", key=f"er_{VER}_{c['id']}")
    if by.get("새 기준"):
        st.markdown("**기준 밖 문제 (새 기준 후보)**")
        for p in by["새 기준"]:
            st.caption(f"{p['session']}: {p['after']}")
    nid = st.text_input("새 기준 id (추가할 때만, 예: E5)", "")
    ntitle = st.text_input("새 기준 이름", "")
    ntext = st.text_area("새 기준 문장", "", height=80)
    target = J.next_version_file(crit)
    ok = st.checkbox(f"고친 기준을 새 파일 {target}로 저장합니다")
    if st.button("새 버전 저장", disabled=not ok):
        new = json.loads(json.dumps(crit))
        m = __import__("re").search(r"v(\d+)", VER)
        new["version"] = f"l2-v{int(m.group(1)) + 1}" if m else VER + "-new"
        log = []
        for c in new["criteria"]:
            if edited[c["id"]].strip() != c["text"].strip():
                log.append({"id": c["id"], "before": c["text"], "after": edited[c["id"]].strip(), "reason": reasons[c["id"]]})
                c["text"] = edited[c["id"]].strip()
        if nid.strip() and ntext.strip():
            new["criteria"].append({"id": nid.strip(), "title": ntitle.strip(), "group": "추가", "text": ntext.strip()})
            log.append({"id": nid.strip(), "before": "", "after": ntext.strip(), "reason": "새 기준"})
        new[f"changes_from_{VER}"] = log
        new["based_on"] = cfile
        new["saved_at"] = now()
        if (J.CASES / target).exists():
            st.error(f"{target} 이 이미 있어요. 기준 파일을 그 버전으로 바꾼 뒤 다시 고치세요.")
        elif not log:
            st.warning("바뀐 문장이 없어요.")
        else:
            (J.CASES / target).write_text(json.dumps(new, ensure_ascii=False, indent=1), encoding="utf-8")
            st.success(f"{target} 저장 ({len(log)}곳 변경). 사이드바에서 이 파일을 골라 다시 판정하세요.")
