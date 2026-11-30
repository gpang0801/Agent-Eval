"""판정 의논 화면: 한 응답을 놓고 GPT 판정자와 대화하며 기준을 다듬는다.

실행: streamlit run src/app/judge_chat.py --server.port 8502
(판정 시트 review_app.py와 함께 띄우려면 포트를 다르게)
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import streamlit as st
from dotenv import load_dotenv

from app.config import load_config
from app.criteria.loader import load_criteria
from app.integrations.data.store import DataStore
from app.judge import compare as cmp
from app.judge import gpt_judge
from app.judge import proposals as props
import importlib

import app.judge.bundle as _bundle_mod

import app.judge.schema as _schema_mod
import app.judge.prompts as _prompts_mod

# 판정 자료·판정 형식 코드를 고치면 서버를 다시 켜지 않아도 반영
for _m in (_bundle_mod, _schema_mod, _prompts_mod, gpt_judge):
    importlib.reload(_m)


def build_bundle(store, trace, criteria=None):
    b = _bundle_mod.build_bundle(store, trace)
    ver = str(getattr(criteria, "version", "") or "")
    if ver and ver < "v3.7":  # 몸무게 범위 계산은 v3.7 기준의 것: 이전 기준으로 판정할 때는 빼서 답을 흘리지 않음
        b.pop("wearer_for_similar_body", None)
        for p in b.get("recommended_products", []):
            for r in p.get("reviews_all", []):
                r.pop("weight_diff_kg", None); r.pop("similar_body", None)
    return b
from app.judge.chat import (RESOLUTIONS, OpenAIChat, chat_system_prompt, opening_message, save_session,
                            stage_disagreements)
from app.judge.gpt_judge import read_jsonl
from app.schemas.trace import Trace

load_dotenv(ROOT / ".env")

HUMAN = ROOT / "labels" / "review_labels_v3.jsonl"
JUDGMENTS = ROOT / "labels" / "judge" / "gpt_judgments.jsonl"
CHATS = ROOT / "labels" / "judge" / "gpt_chats.jsonl"
REVIEWS = ROOT / "labels" / "judge" / "gpt_reviews.jsonl"
DECISIONS = ROOT / "labels" / "judge" / "proposal_decisions.jsonl"
VERDICT_KO = {"PASS": "통과", "FAIL": "실패", "SKIP": "보지 않음", "NA": "해당 없음", None: "-"}


@st.cache_resource
def load_store():
    cfg = load_config(ROOT / "config.yaml")
    return DataStore.from_config(cfg, root=ROOT)


def setup():
    """설정과 기준은 매번 다시 읽는다 (config의 기준 버전을 바꾸면 바로 반영)."""
    cfg = load_config(ROOT / "config.yaml")
    g = cfg.get("gpt_judge") or {}
    model = os.environ.get("OPENAI_JUDGE_MODEL") or g.get("model") or "gpt-4.1"
    criteria = load_criteria(g.get("criteria_version") or cfg.get("criteria_version") or "v3.4")
    return cfg, model, criteria, load_store()


def list_runs(cfg) -> list[Path]:
    """새로 저장된 실행도 보이도록 매번 다시 읽는다 (캐시하지 않음)."""
    return sorted((ROOT / cfg.get("runs_dir", "runs/")).rglob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)


def load_trace(path: Path) -> Trace:
    return Trace.model_validate(json.loads(path.read_text(encoding="utf-8")))


def cell(v) -> str:
    return str(v if v is not None else "-").replace("|", "／").replace("\n", " ").replace("~", "\\~")


TF = {"PASS": "T", "FAIL": "F", "SKIP": "-", "NA": "-", None: "-"}


def main() -> None:
    st.set_page_config(page_title="판정 의논", layout="wide")
    cfg, model, criteria, store = setup()
    runs = list_runs(cfg)
    humans = cmp.human_labels(HUMAN, criteria.version)
    judges = cmp.judge_labels(JUDGMENTS, criteria.version, model)

    def label(p: Path) -> str:
        mark = ("사람✓ " if p.stem in humans else "") + ("GPT✓ " if p.stem in judges else "")
        try:
            t = json.loads(p.read_text(encoding="utf-8"))
            return f"{mark}{t.get('session_user_id')} · {(t.get('query') or '')[:24]}"
        except Exception:
            return p.name

    picked = st.sidebar.selectbox("실행", [str(p) for p in runs], format_func=lambda s: label(Path(s)), key="run_pick")
    path = Path(picked)
    trace = load_trace(path)
    rid = trace.run_id
    bundle = gpt_judge_bundle(store, trace, criteria)
    human, judge_row = humans.get(rid), judges.get(rid)
    st.title("판정 의논")

    # 1. 입력
    st.markdown("#### 입력")
    prof = (bundle["user"].get("profile") or {})
    st.markdown(f"**{trace.query}**")
    st.caption(f"{trace.session_user_id} · {prof.get('height_cm', '-')}cm · {prof.get('weight_kg', '-')}kg · "
               f"{prof.get('body_type', '-')}")

    # 2. 최종 결과
    st.markdown("#### 최종 결과")
    with st.container(border=True):
        st.markdown((trace.final.message if trace.final else "").replace("~", "\\~") or "_응답 없음_")
    recs = [f"{p.get('name')} · {p.get('recommended_size') or '사이즈 없음'}" for p in bundle["recommended_products"]]
    st.caption("추천: " + (", ".join(recs) or "없음"))

    # 3. 기준별 T/F와 이유
    st.markdown("#### 기준별 판정")
    if not judge_row and st.button("GPT 판정 실행"):
        with st.spinner("GPT 판정 중"):
            gpt_judge.judge_one(gpt_judge.OpenAIClient(model), model, criteria, bundle, JUDGMENTS,
                                review_path=REVIEWS, human=human)
        st.rerun()
    h2 = (human or {}).get("L2") or {}
    hs, ht, hr = h2.get("stages") or {}, h2.get("types") or {}, h2.get("reasons") or {}
    js = {s["stage_id"]: s for s in (judge_row or {}).get("output", {}).get("stages", [])}
    l1 = bundle.get("code_checks_L1") or {}
    l1_fail = [k for k, v in l1.items() if v == "FAIL"]
    st.caption("1층 코드 검사: " + (" · ".join(f"{k} {'F' if v == 'FAIL' else 'T'}" for k, v in l1.items()
                                             if k.startswith("L1-")) or "없음")
               + (" → 최종 실패 (2층은 따로 판정)" if l1_fail else ""))
    rows = ["| 기준 | 나 | 내 이유 | GPT | GPT 이유 |", "|---|---|---|---|---|"]
    ISSUE = {"ambiguous": " ❔애매", "not_covered": " ❔기준 없음"}

    def with_types(v, types):
        return f"{TF.get(v, v)} ({'·'.join(types)})" if v == "FAIL" and types else TF.get(v, v)

    for sid, name, *_ in criteria.stages:
        hv, g = hs.get(sid), js.get(sid) or {}
        gv = g.get("verdict")
        mark = " ⚠" if hv and gv and hv != gv and not {"SKIP", "NA"} & {hv, gv} else ""
        if hv == gv == "FAIL" and ht.get(sid) is not None and g.get("types") is not None \
                and set(ht[sid]) != set(g["types"]):
            mark = " ⚠유형"
        why = "" if gv in ("SKIP", "NA") else cell(g.get("critique", ""))
        issue = ISSUE.get((g.get("issue") or {}).get("type"), "")
        rows.append(f"| {name}{mark} | {with_types(hv, ht.get(sid))} | {cell(hr.get(sid, ''))} | "
                    f"{with_types(gv, g.get('types'))}{issue} | {why} |")
    hf, gf = (human or {}).get("final"), (judge_row or {}).get("output", {}).get("final")
    rows.append(f"| **최종** | **{TF.get(hf, '-')}** | | **{TF.get(gf, '-')}** | {cell((judge_row or {}).get('output', {}).get('criteria_memo') or '')} |")
    st.markdown("\n".join(rows))
    if human and human.get("reason"):
        st.caption("내 이유: " + cell(human["reason"]))

    # 기준 검토 제안 (판정용 LLM이 낸 것, 승인은 사람이)
    mine = [p for p in props.all_proposals(REVIEWS, DECISIONS, criteria.version) if p["run_id"] == rid]
    if mine:
        st.markdown("#### 기준 수정 제안")
        for p in mine:
            with st.container(border=True):
                st.markdown(f"**{props.TYPE_KO.get(p['type'], p['type'])}** · {', '.join(p['target'])} · 상태 {p['status']}")
                if p["before"]:
                    st.caption("전: " + cell(p["before"]))
                st.markdown("후: " + cell(p["after"]))
                st.caption("계기: " + cell(p["trigger"]) + " · 이유: " + cell(p["reason"]))
                if p["status"] == "pending":
                    note = st.text_input("메모", key=f"n::{p['proposal_id']}")
                    c1, c2 = st.columns(2)
                    if c1.button("승인", key=f"a::{p['proposal_id']}"):
                        props.decide(DECISIONS, p["proposal_id"], "approved", note)
                        st.rerun()
                    if c2.button("거절", key=f"r::{p['proposal_id']}"):
                        props.decide(DECISIONS, p["proposal_id"], "rejected", note)
                        st.rerun()
        st.caption("승인한 제안은 기준 문서(src/app/criteria/<버전>.yaml)에 직접 옮기고 버전을 올리세요.")

    # 의논
    st.markdown("#### 의논")
    key = f"chat::{rid}"
    msgs: list[dict[str, str]] = st.session_state.setdefault(key, [])
    for m in msgs[1:]:
        with st.chat_message(m["role"]):
            st.markdown(m["content"].replace("~", "\\~"))
    q = st.chat_input("GPT에게 묻거나 반박하세요", disabled=not judge_row)
    if len(msgs) > 2 and st.button("지금까지 정리해 줘"):
        q = "지금까지 합의한 점, 남은 쟁점, 기준 수정 제안을 정리해 줘."
    if q:
        if not msgs:  # 첫 질문에 자료와 두 판정을 함께 보냄
            reviews = [r for r in read_jsonl(REVIEWS) if r["run_id"] == rid and not r.get("tag")]
            msgs.append({"role": "user", "content": opening_message(bundle, judge_row, human,
                                                                    stage_disagreements(judge_row, human, criteria),
                                                                    reviews[-1] if reviews else None)})
            msgs.append({"role": "assistant", "content": "자료와 두 판정을 읽었습니다. 어떤 점부터 이야기할까요?"})
        msgs.append({"role": "user", "content": q})
        with st.spinner("GPT가 자료를 확인하는 중"):
            text, _ = OpenAIChat(model).reply(chat_system_prompt(criteria), msgs)
        msgs.append({"role": "assistant", "content": text})
        st.rerun()

    if len(msgs) > 2:
        proposals = [l for m in msgs if m["role"] == "assistant" for l in m["content"].splitlines() if "기준 수정 제안" in l]
        with st.form(f"res::{rid}"):
            res = st.radio("결론", list(RESOLUTIONS), format_func=RESOLUTIONS.get, horizontal=True)
            prop = st.text_input("기준 수정 제안", value=proposals[-1] if proposals else "")
            if st.form_submit_button("결론 저장"):
                save_session(CHATS, {
                    "run_id": rid, "query": trace.query, "judge_model": model, "criteria_version": criteria.version,
                    "disagreements": stage_disagreements(judge_row, human, criteria), "resolution": res,
                    "criteria_proposal": prop.strip(), "judge_first": (judge_row or {}).get("output"),
                    "human": human, "transcript": msgs[2:],
                })
                st.success("저장했어요")


def gpt_judge_bundle(store, trace, criteria=None):
    b = build_bundle(store, trace, criteria)
    return {k: v for k, v in b.items() if not k.startswith("_")}


if __name__ == "__main__":
    main()
