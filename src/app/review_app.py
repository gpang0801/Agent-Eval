"""판정 시트 형태의 추천 실행·판정 화면.

한 화면에서 질문 → 사용자와 구매 이력 → 최종 응답과 추천 상품 → 사이즈 근거 비교표
→ 추천 상품 리뷰 → 실행 과정 → 1층 코드 검사 → 2층 사람 판정(단계별 따로) 순서로 봅니다.

실행: streamlit run src/app/review_app.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import streamlit as st
from dotenv import load_dotenv

from app.config import load_config
from app.criteria.loader import Criteria, load_criteria
from app.integrations.data.store import DataStore
from app.judge import gpt_judge
from app.judge.bundle import build_bundle
from app.integrations.llm.client import AnthropicModelClient
from app.integrations.llm.prompts.loader import PROMPT_DIR
from app.schemas.case import Case
from app.schemas.trace import Trace, TraceStep
from app.services.l1 import L1_GATE, L1_NAMES, run_checks
from app.services.run_agent import build_service_config, run_assistant, save_trace

load_dotenv(ROOT / ".env")

RUNS_DIR_NAME = "streamlit"
LABELS_PATH = ROOT / "labels" / "review_labels_v3.jsonl"
GPT_JUDGMENTS = ROOT / "labels" / "judge" / "gpt_judgments.jsonl"
GPT_DISCUSSIONS = ROOT / "labels" / "judge" / "gpt_discussions.jsonl"
# 사람이 v3.1로 저장한 원인 코드를 지금 기준(v3.2) 단계로 맞춘다. 의논 단계의 기본값으로만 쓴다.
CAUSE_NOW = {
    "1-조건위반": "1-조건위반",
    "2-근거왜곡": "3-근거왜곡",
    "3-판단오류": "4-판단오류",
    "4-단정": "5-단정",
    "5-요청미충족": "6-요청미충족",
}
VERDICT_KO = {"PASS": "맞음", "FAIL": "틀림", "SKIP": "보지 않음", "NA": "해당 없음"}

TOOL_KO = {
    "search_products": "상품 검색",
    "get_product_detail": "상품 상세",
    "get_product_reviews": "리뷰 조회",
    "get_user_profile": "사용자 정보 조회",
    "get_user_interactions": "구매 이력 조회",
    "final_answer": "최종 응답",
}
COLOR_KO = {
    "charcoal": "차콜", "brown": "브라운", "black": "블랙", "khaki": "카키", "ivory": "아이보리", "navy": "네이비",
    "beige": "베이지", "olive": "올리브", "gray": "그레이", "indigo": "인디고", "light blue": "라이트 블루",
    "mocha": "모카", "melange gray": "멜란지 그레이", "burgundy": "버건디", "light gray": "라이트 그레이",
    "sky blue": "스카이 블루", "green": "그린", "cream": "크림", "white": "화이트", "butter": "버터(연노랑)",
    "pink": "핑크", "oatmeal": "오트밀",
}
FIT_KO = {"slim": "슬림", "regular": "레귤러", "straight": "스트레이트", "wide": "와이드", "relaxed": "릴랙스", "oversized": "오버핏"}
CAT_KO = {"top": "상의", "bottom": "하의", "outer": "아우터", "shoes": "신발"}
SUB_KO = {
    "slacks": "슬랙스", "jeans": "청바지", "wide_pants": "와이드 팬츠", "chinos": "치노 팬츠", "cargo": "카고 팬츠",
    "jogger": "조거 팬츠", "shirt": "셔츠", "knit": "니트", "sweatshirt": "맨투맨", "tshirt": "반팔 티",
}
MEASURE_ORDER = ("가슴단면", "어깨너비", "소매길이", "허리단면", "엉덩이단면", "허벅지단면", "밑위", "밑단단면", "총장")

TO_CODE = {"통과": "PASS", "실패": "FAIL", "해당 없음": "NA"}
FROM_CODE = {v: k for k, v in TO_CODE.items()}


# ---------------------------------------------------------------- data helpers
def extra(model) -> dict:
    if model is None:
        return {}
    data = model.model_dump()
    data.update(model.model_extra or {})
    return data


def colors_ko(colors) -> str:
    return " / ".join(COLOR_KO.get(c, c) for c in (colors or []))


def money(price) -> str:
    return f"{int(price):,}원" if isinstance(price, (int, float)) else "-"


def cell(value) -> str:
    """Markdown table cell: no pipes or line breaks."""
    text = "" if value is None else str(value)
    return text.replace("|", "／").replace("~", "\\~").replace("\n", " ").strip() or "-"


def md_table(headers: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return "\n".join(out)


def profile_text(store: DataStore, user_id: str | None) -> str:
    user = store.get_user(user_id or "")
    if not user or not user.profile:
        return "프로필 없음"
    p = user.profile
    bits = [f"{p.height_cm:g}cm" if p.height_cm else "", f"{p.weight_kg:g}kg" if p.weight_kg else "",
            p.body_type or "", f"{p.age}세" if p.age else ""]
    return " · ".join(b for b in bits if b)


def measure_keys(chart_row: dict | None) -> list[str]:
    if not isinstance(chart_row, dict):
        return []
    ordered = [k for k in MEASURE_ORDER if chart_row.get(k) is not None]
    return ordered + [k for k in chart_row if k not in ordered and chart_row.get(k) is not None]


def measure_label(chart_row: dict | None) -> str:
    keys = measure_keys(chart_row)
    if not keys or not isinstance(chart_row, dict):
        return "-"
    return " · ".join(f"{k} {chart_row[k]}" for k in keys)


def review_rows(store: DataStore, product_id: str) -> list[dict]:
    rows = []
    for r in store.reviews:
        if r.product_id != product_id:
            continue
        d = extra(r)
        rv = d.get("reviewer") or store.reviewer_info(r) or {}
        rows.append({
            "who": " · ".join(x for x in (f"{rv['height_cm']}cm" if rv.get("height_cm") else "",
                                           f"{rv['weight_kg']}kg" if rv.get("weight_kg") else "") if x) or "체형 비공개",
            "height": rv.get("height_cm"), "weight": rv.get("weight_kg"), "size": rv.get("selected_size") or "-",
            "rating": d.get("rating"), "survey": d.get("size_survey") or d.get("fit_feedback") or "-",
            "length": d.get("length_survey") or "-", "text": d.get("text") or "",
        })
    return rows


def rec_size(trace: Trace) -> dict[str, str | None]:
    """product_id → size. The size lives in the final_answer arguments."""
    sizes: dict[str, str | None] = {}
    for step in trace.steps:
        if step.tool == "final_answer":
            for r in (step.arguments or {}).get("recommendations") or []:
                if isinstance(r, dict) and r.get("product_id"):
                    sizes[str(r["product_id"])] = r.get("size")
    for r in (trace.final.recommendations if trace.final else []):
        sizes.setdefault(r.product_id, getattr(r, "size", None))
    return sizes


# ---------------------------------------------------------------- runs and labels
def load_labels() -> dict[tuple[str, str, str], dict]:
    out: dict[tuple[str, str], dict] = {}
    if LABELS_PATH.exists():
        for line in LABELS_PATH.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                out[(row["run_id"], row.get("annotator", "A"), row.get("criteria_version", "v3"))] = row
    return out


def save_label(row: dict) -> None:
    labels = load_labels()
    labels[(row["run_id"], row["annotator"], row["criteria_version"])] = row
    LABELS_PATH.parent.mkdir(parents=True, exist_ok=True)
    LABELS_PATH.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in labels.values()) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- sections
def section_user(store: DataStore, user_id: str | None) -> None:
    st.markdown(f"#### 사용자 · {user_id or '-'}")
    st.caption(profile_text(store, user_id))
    items = [i for i in store.interactions_for(user_id or "")]
    if not items:
        st.caption("구매 이력이 없습니다.")
        return
    rows = []
    for i in sorted(items, key=lambda x: x.timestamp or ""):
        p = store.get_product(i.product_id)
        pd, idata = extra(p), extra(i)
        chart_row = idata.get("size_measure") or (pd.get("size_chart") or {}).get(i.selected_size or "")
        fb = (i.fit_feedback or "평가 없음") + (f"({idata['fit_part']})" if idata.get("fit_part") else "")
        rows.append([(i.timestamp or "")[:10], pd.get("name") or i.product_id, SUB_KO.get(pd.get("subcategory"), pd.get("subcategory")),
                     FIT_KO.get(pd.get("fit"), pd.get("fit")), i.selected_size, (f"★{i.rating}" if getattr(i, "rating", None) else "-"), fb, idata.get("length_feedback") or "-",
                     measure_label(chart_row)])
    st.markdown(md_table(["날짜", "상품", "종류", "핏", "사이즈", "별점", "사이즈 평가", "기장", "그 사이즈 실측 (cm)"], rows))
    texts = [(extra(i).get("review_text"), i.product_id) for i in items if extra(i).get("review_text")]
    if texts:
        with st.expander(f"이 사용자가 남긴 후기 {len(texts)}개"):
            for t, pid in texts:
                st.markdown(f"- **{cell((store.get_product(pid) and store.get_product(pid).name) or pid)}**: {t}")


def section_product(store: DataStore, pid: str, size: str | None, user_id: str | None, fetched_reviews: bool) -> None:
    p = store.get_product(pid)
    if not p:
        st.error(f"데이터에 없는 상품입니다: {pid}")
        return
    d = extra(p)
    owned = any(i.product_id == pid and i.event_type == "purchase" for i in store.interactions_for(user_id or ""))
    st.markdown(f"#### 추천 상품 · {d.get('brand', '')} {d.get('name', '')}" + ("  ⚠️ 이미 구매한 상품" if owned else ""))
    facts = [
        ["가격", money(d.get("price"))], ["추천 사이즈", size or "사이즈 없음"],
        ["종류", f"{CAT_KO.get(d.get('category'), d.get('category'))} · {SUB_KO.get(d.get('subcategory'), d.get('subcategory'))}"],
        ["색", colors_ko(d.get("colors"))], ["핏", FIT_KO.get(d.get("fit"), d.get("fit"))],
        ["소재", d.get("material") or d.get("description")], ["무늬 · 계절", f"{d.get('pattern') or '-'} · {d.get('season') or '-'}"],
        ["특성", " · ".join(f"{k} {v}" for k, v in {**(d.get("material_info") or {}), **(d.get("details") or {})}.items())],
        ["상품 설명", d.get("description") or "-"],
        ["평점", f"{d.get('rating')} (리뷰 {d.get('review_count')}개)"],
    ]
    st.markdown(md_table(["항목", "내용"], facts))
    chart = d.get("size_chart") or {}
    if chart:
        keys = list(next(iter(chart.values())).keys())
        st.markdown("**사이즈표 (cm)**  · 추천 사이즈는 ▶ 표시")
        st.markdown(md_table(["사이즈", *keys], [[("▶ " if s == size else "") + s, *[m.get(k) for k in keys]] for s, m in chart.items()]))
        if d.get("size_chart_note"):
            st.caption(d["size_chart_note"])
    rv = review_rows(store, pid)
    if rv:
        dist = Counter(r["survey"] for r in rv)
        dlen = Counter(r["length"] for r in rv)
        st.markdown("**리뷰 사이즈 평가 분포:** " + " · ".join(f"{k} {v}" for k, v in dist.most_common())
                    + "  /  **기장:** " + " · ".join(f"{k} {v}" for k, v in dlen.most_common()))
    if not fetched_reviews:
        st.caption("※ 이번 실행에서 도우미는 이 상품의 리뷰를 조회하지 않았습니다.")


def section_size_basis(store: DataStore, pid: str, size: str | None, user_id: str | None) -> None:
    p = store.get_product(pid)
    if not p:
        return
    d = extra(p)
    sub = d.get("subcategory")
    cat = d.get("category")
    rec_chart = (d.get("size_chart") or {}).get(size or "") or {}
    buys = [i for i in store.interactions_for(user_id or "") if i.event_type == "purchase"
            and extra(store.get_product(i.product_id)).get("subcategory") == sub]
    scope = "같은 종류"
    if not buys:
        buys = [i for i in store.interactions_for(user_id or "") if i.event_type == "purchase"
                and extra(store.get_product(i.product_id)).get("category") == cat]
        scope = f"같은 종류 없음 · {CAT_KO.get(cat or '', cat)} 전체"
    history = []
    for i in buys:
        q, idata = extra(store.get_product(i.product_id)), extra(i)
        chart_row = idata.get("size_measure") or (q.get("size_chart") or {}).get(i.selected_size or "") or {}
        fb = (i.fit_feedback or "평가 없음") + (f"({idata['fit_part']})" if idata.get("fit_part") else "") + \
             (f" · 기장 {idata['length_feedback']}" if idata.get("length_feedback") else "")
        history.append((q, i, chart_row if isinstance(chart_row, dict) else {}, fb))
    keys: list[str] = []
    for chart_row in [rec_chart, *[h[2] for h in history]]:
        for k in measure_keys(chart_row):
            if k not in keys:
                keys.append(k)
    if not keys:
        keys = ["총장"]

    def cells(chart_row: dict) -> list:
        return [chart_row.get(k) if isinstance(chart_row, dict) and chart_row.get(k) is not None else "-" for k in keys]

    rows = [["추천", f"{d.get('name')}", size or "-", *cells(rec_chart), ""]]
    for q, i, chart_row, fb in history:
        rows.append([f"구매 이력({scope})", f"{q.get('name')} · {FIT_KO.get(q.get('fit'), q.get('fit'))}", i.selected_size,
                     *cells(chart_row), fb])
    user = store.get_user(user_id or "")
    h = user.profile.height_cm if user and user.profile else None
    w = user.profile.weight_kg if user and user.profile else None
    similar = [r for r in review_rows(store, pid) if h and w and r["height"] and r["weight"]
               and abs(r["height"] - h) <= 4 and abs(r["weight"] - w) <= 5]
    for r in similar:
        rows.append(["비슷한 체형 리뷰", r["who"], r["size"], *[""] * len(keys), f"{r['survey']} · 기장 {r['length']} · \"{r['text']}\""])
    if not similar:
        rows.append(["비슷한 체형 리뷰", "키 ±4cm · 몸무게 ±5kg 리뷰어 없음", "", *[""] * len(keys), ""])
    st.markdown("#### 사이즈 근거 비교표")
    st.caption(f"사용자 {profile_text(store, user_id)} · 화면에 있는 숫자만 모았어요. 맞다·안 맞다는 직접 판단해 주세요.")
    st.markdown(md_table(["근거", "상품·리뷰어", "사이즈", *keys, "사이즈 평가"], rows))


def section_reviews(store: DataStore, pid: str) -> None:
    rv = review_rows(store, pid)
    with st.expander(f"추천 상품 리뷰 전체 {len(rv)}개", expanded=False):
        st.markdown(md_table(["작성자", "산 사이즈", "평점", "사이즈 평가", "기장", "내용"],
                             [[r["who"], r["size"], r["rating"], r["survey"], r["length"], r["text"]] for r in rv]))


def step_summary(step: TraceStep) -> str:
    res = step.result
    if isinstance(res, dict):
        if res.get("error"):
            return f"오류: {res.get('error')}"
        for key, label in (("products", "상품"), ("reviews", "리뷰"), ("interactions", "이력")):
            if isinstance(res.get(key), list):
                names = ", ".join(str(x.get("name") or x.get("product_id") or "") for x in res[key][:5] if isinstance(x, dict))
                return f"{label} {len(res[key])}건" + (f" · {names}" if key == "products" and names else "")
        if res.get("name"):
            return f"{res.get('name')} · {money(res.get('price'))} · {colors_ko(res.get('colors'))} · {FIT_KO.get(res.get('fit'), res.get('fit'))}"
        if res.get("profile"):
            return json.dumps(res.get("profile"), ensure_ascii=False)
    return ""


def section_steps(trace: Trace) -> None:
    st.markdown(f"#### 실행 과정 · {len(trace.steps)}단계")
    called = {s.tool for s in trace.steps}
    look = "조회함" if {"get_user_profile", "get_user_interactions"} & called else "조회 안 함"
    st.caption(f"사용자 정보·구매 이력: {look} · 리뷰: {'조회함' if 'get_product_reviews' in called else '조회 안 함'}")
    rows = []
    for s in trace.steps:
        args = {k: v for k, v in (s.arguments or {}).items() if k not in ("message",)}
        rows.append([s.idx + 1, TOOL_KO.get(s.tool, s.tool), json.dumps(args, ensure_ascii=False)[:120], step_summary(s)])
    st.markdown(md_table(["#", "도구", "인자", "결과 요약"], rows))
    with st.expander("단계별 원본 결과"):
        for s in trace.steps:
            st.markdown(f"**{s.idx + 1}. {TOOL_KO.get(s.tool, s.tool)}** `{s.tool}`")
            st.json({"arguments": s.arguments, "result": s.result}, expanded=False)


def section_code_checks(store: DataStore, trace: Trace) -> dict[str, str]:
    case = Case(case_id=trace.case_id or "UI", user_id=trace.session_user_id, query=trace.query or "",
                context_sources=["user_profile", "interaction_history"])
    try:
        verdicts = run_checks(case, trace, store)
    except Exception as exc:  # keep the page usable even if a check breaks
        st.warning(f"코드 검사를 실행하지 못했습니다: {exc}")
        return {}
    out = {v.item_id: v.verdict for v in verdicts}
    def ev(v):
        shown = [e for e in v.evidence if not str(e).startswith(("duplicate_call_stat", "info:", "확인 필요:"))]
        return " / ".join(shown)[:240] or "걸린 것 없음"
    rows = [[f"{v.item_id} {L1_NAMES[v.item_id]}", FROM_CODE.get(v.verdict, v.verdict), ev(v)]
            for v in verdicts if v.item_id in L1_GATE]
    unsure = [str(e).removeprefix("확인 필요: ") for v in verdicts if v.item_id in L1_GATE
              for e in v.evidence if str(e).startswith("확인 필요:")]
    called = {s.tool for s in trace.steps}
    sizes = rec_size(trace)
    rows.append(["사실", "사용자 정보·구매 이력", "조회함" if {"get_user_profile", "get_user_interactions"} & called else "조회 안 함"])
    rows.append(["사실", "추천 사이즈", ", ".join(f"{k}: {v or '없음'}" for k, v in sizes.items()) or "추천 없음"])
    st.markdown("#### 1층 · 코드 검사")
    st.caption("1층은 코드로만 판정합니다. 하나라도 실패면 최종 실패지만, 추천이 있으면 2층도 따로 판정합니다.")
    st.markdown(md_table(["항목", "코드 결과", "근거"], rows))
    if unsure:
        st.caption("코드가 조회 결과에서 찾지 못한 숫자 (계산·범위일 수 있어 실패로 두지 않음, ② 전달에서 확인): "
                   + " · ".join(dict.fromkeys(unsure)))
    return out


def human_rows(run_id: str) -> list[dict]:
    return [row for (rid, _, _), row in load_labels().items() if rid == run_id]


def latest_gpt(run_id: str, version: str | None = None) -> dict | None:
    rows = [r for r in gpt_judge.read_jsonl(GPT_JUDGMENTS) if r.get("run_id") == run_id and not r.get("tag")]
    same = [r for r in rows if r.get("criteria_version") == version]
    rows = same or rows
    return rows[-1] if rows else None


def human_stage_verdict(human: dict, stage_id: str) -> str:
    """사람 판정의 단계 값. v3.4부터는 단계별 값을 그대로, 예전 판정은 원인 단계만 FAIL로 본다."""
    stages = (human.get("L2") or {}).get("stages") or {}
    if stages.get(stage_id) in ("PASS", "FAIL"):
        return stages[stage_id]
    cause = (human.get("L2") or {}).get("cause") or ""
    return "FAIL" if stage_id in (cause, CAUSE_NOW.get(cause)) else "PASS"


def section_discuss(store: DataStore, trace: Trace, criteria: Criteria) -> None:
    st.markdown("#### GPT와 의논")
    mine = human_rows(trace.run_id)
    same = [r for r in mine if r.get("criteria_version") == criteria.version]
    human = (same or mine or [None])[-1]
    gpt = latest_gpt(trace.run_id, criteria.version)
    left, right = st.columns(2)
    with left:
        st.markdown("**내 판정**")
        if not human:
            st.caption("이 실행에 저장한 판정이 없습니다.")
        else:
            l2 = human.get("L2") or {}
            failed = [criteria.stage_name(k) for k, v in (l2.get("stages") or {}).items() if v == "FAIL"]
            st.markdown(f"{'실패' if human.get('final') == 'FAIL' else '통과'} · 기준 {human.get('criteria_version')} · 틀린 단계 {', '.join(failed) or '-'}")
            for sid, r in (l2.get("reasons") or {}).items():
                st.caption(f"{criteria.stage_name(sid)}: {r}")
            if human.get("reason"):
                st.write(human["reason"])
            if human.get("criteria_memo"):
                st.caption(human["criteria_memo"])
    with right:
        st.markdown("**GPT 판정**")
        if not gpt:
            st.caption("이 실행에 대한 GPT 판정이 아직 없습니다.")
        else:
            out = gpt.get("output") or {}
            st.markdown(f"{'실패' if out.get('final') == 'FAIL' else '통과'} · {gpt.get('judge_model')} · 기준 {gpt.get('criteria_version')}")
            if out.get("criteria_memo"):
                st.caption(out["criteria_memo"])
            for stage in out.get("stages") or []:
                sid = stage.get("stage_id")
                tag = f" ({'·'.join(stage['types'])})" if stage.get("types") else ""
                with st.expander(f"{criteria.stage_name(sid)} · {VERDICT_KO.get(stage.get('verdict'), stage.get('verdict'))}{tag}"):
                    st.write(stage.get("critique") or "")
                    for quote in stage.get("evidence") or []:
                        st.caption(quote)
    if not gpt or not human:
        return
    stage_ids = [sid for sid, *_ in criteria.stages]
    gpt_v = {s.get("stage_id"): s.get("verdict") for s in (gpt.get("output") or {}).get("stages") or []}
    differ = [sid for sid in stage_ids if gpt_v.get(sid) in ("PASS", "FAIL") and gpt_v[sid] != human_stage_verdict(human, sid)]
    st.caption("사람과 GPT가 다르게 본 단계를 골라 내 이유를 보여주고 GPT의 답을 받습니다. 인용 없이 생각을 바꾸면 유지로 남깁니다."
               + (f" 엇갈린 단계: {', '.join(criteria.stage_name(s) for s in differ)}" if differ else " 엇갈린 단계가 없습니다."))
    stage_id = st.selectbox(
        "의논할 단계",
        stage_ids,
        index=stage_ids.index(differ[0]) if differ else 0,
        format_func=criteria.stage_name,
        key=f"discuss_stage_{trace.run_id}",
    )
    prior = [r for r in gpt_judge.read_jsonl(GPT_DISCUSSIONS) if r.get("run_id") == trace.run_id and r.get("stage_id") == stage_id]
    if prior:
        reply = prior[-1].get("reply") or {}
        st.markdown(f"지난 의논 · {'유지' if reply.get('stance') == 'keep' else '변경'} → {VERDICT_KO.get(reply.get('new_verdict'), reply.get('new_verdict'))}")
        st.write(reply.get("reason") or "")
        if reply.get("criteria_ambiguous"):
            st.caption(f"기준이 애매함 · {reply.get('ambiguity_note') or ''}")
    if st.button("이 단계 의논", key=f"discuss_{trace.run_id}"):
        cfg = load_config(ROOT / "config.yaml")
        model = (cfg.get("gpt_judge") or {}).get("model") or "gpt-4.1"
        client = gpt_judge.OpenAIClient(model)
        bundle = {k: v for k, v in build_bundle(store, trace).items() if not str(k).startswith("_")}
        reasons = (human.get("L2") or {}).get("reasons") or {}
        with st.spinner("GPT가 이 단계를 다시 보는 중"):
            row = gpt_judge.discuss_one(
                client, model, criteria, bundle, gpt, stage_id,
                human_stage_verdict(human, stage_id),
                reasons.get(stage_id) or human.get("reason") or "",
                GPT_DISCUSSIONS,
            )
        reply = row["reply"]
        st.markdown(f"**{'유지' if reply.get('stance') == 'keep' else '변경'} → {VERDICT_KO.get(reply.get('new_verdict'), reply.get('new_verdict'))}**")
        st.write(reply.get("reason") or "")
        for quote in reply.get("evidence") or []:
            st.caption(quote)
        if reply.get("criteria_ambiguous"):
            st.info(reply.get("ambiguity_note") or "두 판정 모두 기준 문서로 설명됩니다.")


def section_judgment(trace: Trace, code: dict[str, str], criteria: Criteria) -> None:
    st.markdown(f"#### 2층 · 사람 판정 (기준 {criteria.version})")
    annot = st.text_input("판정자", value=st.session_state.get("annot", "A"), max_chars=8, key="annot")
    prev = load_labels().get((trace.run_id, annot, criteria.version), {})
    l2p = prev.get("L2", {})
    prev_stages = l2p.get("stages") or {}
    prev_types = l2p.get("types") or {}
    prev_reasons = l2p.get("reasons") or {}
    l1_fail = any(code.get(k) == "FAIL" for k in L1_GATE)
    has_rec = bool(rec_size(trace))
    stages: dict[str, str] = {}
    types: dict[str, list[str]] = {}
    reasons: dict[str, str] = {}
    if l1_fail:
        st.error("1층 코드 검사에서 실패했습니다. 최종은 실패이고, 추천이 있으면 2층도 따로 기록합니다.")
    if not has_rec:
        st.info("추천 상품이 없어 2층은 해당 없음입니다.")
        stages = {sid: "NA" for sid, *_ in criteria.stages}
    else:
        st.caption("단계마다 따로 판정합니다. 앞 단계가 틀려도 뒤 단계를 봅니다. 하나라도 틀리면 최종 실패입니다.")
        if criteria.free:
            with st.expander("판정하지 않는 것 · 사례로 정한 경계"):
                st.markdown("\n".join(f"- {x}" for x in criteria.free))
                if criteria.boundary_cases:
                    st.markdown("**사례로 정한 경계**\n" + "\n".join(f"- {x}" for x in criteria.boundary_cases))
        for code_id, name, question, example in criteria.stages:
            with st.container(border=True):
                st.markdown(f"**{name}** — {question}")
                st.caption(f"실패 예: {example}")
                guide = criteria.guides.get(code_id)
                if guide:
                    with st.expander("판단 기준 보기"):
                        st.markdown(guide)
                ans = st.radio(name, ["맞음", "틀림"], horizontal=True, label_visibility="collapsed",
                               index=1 if prev_stages.get(code_id) == "FAIL" else 0, key=f"s_{code_id}_{trace.run_id}")
                stages[code_id] = "PASS" if ans == "맞음" else "FAIL"
                if ans == "틀림":
                    subs = criteria.sub_items.get(code_id) or ()
                    if subs:
                        cols = st.columns(len(subs))
                        picked = []
                        for col, (sub_id, sub_name, item) in zip(cols, subs):
                            with col:
                                if st.checkbox(sub_name, value=sub_id in (prev_types.get(code_id) or []),
                                               key=f"t_{code_id}_{sub_id}_{trace.run_id}", help=item):
                                    picked.append(sub_id)
                        types[code_id] = picked
                    reasons[code_id] = st.text_input("이 단계 이유 — 응답의 어느 문장이 어떤 자료와 어긋나는지",
                                                     value=prev_reasons.get(code_id, ""), key=f"rs_{code_id}_{trace.run_id}").strip()
    reason = st.text_area("종합 메모 (선택)", value=prev.get("reason", ""), key=f"r_{trace.run_id}", height=70)
    memo = st.text_input("기준 메모 — 기준이 애매하거나 담을 단계가 없을 때", value=prev.get("criteria_memo", ""), key=f"m_{trace.run_id}")
    failed = [sid for sid, v in stages.items() if v == "FAIL"]
    l2_verdict = None if not has_rec else ("FAIL" if failed else "PASS")
    final = "FAIL" if l1_fail or failed else "PASS"
    where = []
    if l1_fail:
        where.append("1층 " + ", ".join(k for k in L1_GATE if code.get(k) == "FAIL"))
    if failed:
        where.append("2층 " + ", ".join(criteria.stage_name(s) + (f"({'·'.join(types[s])})" if types.get(s) else "") for s in failed))
    st.markdown(f"**최종 판정 (자동): {'실패' if final == 'FAIL' else '통과'}{' · ' + ' / '.join(where) if where else ''}**")
    missing = [criteria.stage_name(s) for s in failed if not reasons.get(s)]
    missing += [criteria.stage_name(s) + " 유형" for s in failed if criteria.sub_items.get(s) and not types.get(s)]
    if st.button("판정 저장", type="primary", disabled=bool(missing), key=f"save_{trace.run_id}"):
        save_label({
            "run_id": trace.run_id, "case_id": trace.case_id, "user_id": trace.session_user_id, "query": trace.query,
            "annotator": annot, "criteria_version": criteria.version,
            "L1": {"source": "code", **{k: code.get(k) for k in L1_GATE}},
            "L2": {"verdict": l2_verdict, "cause": failed[0] if failed else None, "stages": stages,
                   "types": types, "reasons": reasons},
            "final": final, "reason": reason.strip() or "; ".join(f"{s}: {r}" for s, r in reasons.items() if r),
            "criteria_memo": memo.strip(),
            "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })
        st.success(f"저장했어요: {LABELS_PATH.relative_to(ROOT)}")
    if missing:
        st.caption("틀림으로 둔 단계는 이유와 (② 근거는) 유형을 적어야 저장할 수 있어요: " + ", ".join(missing))


# ---------------------------------------------------------------- page
def saved_runs(runs_dir: Path, service, criteria_version: str) -> list[tuple[Path, str]]:
    """지금 모델·프롬프트로 돌린 저장 실행 목록. 판정을 저장한 실행은 ✓로 표시."""
    judged = {rid for (rid, _, ver) in load_labels() if ver == criteria_version}
    out = []
    for p in sorted(runs_dir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        sc = d.get("service_config") or {}
        if sc.get("model") != service.model or sc.get("prompt_version") != service.prompt_version:
            continue
        mark = "✓ " if d.get("run_id") in judged else "· "
        q = (d.get("query") or "").replace("\n", " ")
        out.append((p, f"{mark}{d.get('session_user_id')} · {q[:28]}{'…' if len(q) > 28 else ''}"))
    return out


def batch_queue(criteria_version: str) -> list[tuple[str, str, bool]]:
    """묶음 100 사람 검토 목록(review_key.json 순서). GPT 판정·숨긴 정답은 읽지 않고 번호·run_id만 쓴다."""
    key = ROOT / "results" / "batch100" / "review_key.json"
    if not key.exists():
        return []
    judged = {rid for (rid, _, ver) in load_labels() if ver == criteria_version}
    out = []
    for item in json.loads(key.read_text(encoding="utf-8")):
        rid = item["run_id"]
        path = ROOT / "runs" / "batch100" / f"{rid}.json"
        if not path.exists():
            continue
        q = (json.loads(path.read_text(encoding="utf-8")).get("query") or "").replace("\n", " ")
        mark = "✓" if rid in judged else "·"
        out.append((rid, f"{item['n']:>2}. {mark} {q[:30]}{'…' if len(q) > 30 else ''}", rid in judged))
    return out


def main() -> None:
    st.set_page_config(page_title="추천 판정 시트", layout="wide")
    cfg = load_config(ROOT / "config.yaml")
    store = DataStore.from_config(cfg, root=ROOT)
    service, system_prompt = build_service_config(cfg, ROOT, store)
    batch_mode = st.sidebar.radio("판정할 묶음", ["직접 실행", "묶음 100 · 사람 검토 40건"], key="mode") != "직접 실행"
    # 묶음 100은 GPT가 v3.7로 판정했으므로 사람도 같은 기준으로 판정한다(비교용).
    crit_ver = (cfg.get("gpt_judge") or {}).get("criteria_version", "v3.7") if batch_mode else cfg.get("criteria_version", "v3.4")
    criteria = load_criteria(crit_ver)
    prompt_file = PROMPT_DIR / f"system_{service.prompt_version}.md"

    if batch_mode:
        with st.sidebar:
            queue = batch_queue(criteria.version)
            st.markdown(f"### 사람 검토 {len(queue)}건")
            st.caption(f"판정 완료 {sum(1 for q in queue if q[2])}/{len(queue)} · 기준 {criteria.version} · GPT 판정과 숨긴 정답은 가려 둠")
            names = [q[0] for q in queue]
            labels = {q[0]: q[1] for q in queue}
            picked = st.session_state.get("bpicked")
            pick = st.selectbox("검토 목록 순서", names, index=names.index(picked) if picked in names else 0,
                                format_func=lambda n: labels[n], key="bpick")
            st.session_state["bpicked"] = pick
            st.session_state["current"] = str(ROOT / "runs" / "batch100" / f"{pick}.json")
    if not batch_mode:
        with st.sidebar:
            st.markdown("### 실행")
            users = list(store.users)
            uid = st.selectbox("사용자", users, format_func=lambda u: f"{u} · {profile_text(store, u)}", key="uid")
            query = st.text_area("질문", key="q", height=120, placeholder="추천받고 싶은 내용을 입력하세요.")
            st.caption(f"모델 {service.model} · 프롬프트 {prompt_file.name} · 기준 {criteria.path.name} · 최대 {service.max_steps}단계")
            if st.button("추천 실행", type="primary", disabled=not (query or "").strip()):
                case = Case(case_id="UI", user_id=uid, query=query.strip(), context_sources=["user_profile", "interaction_history"])
                client = AnthropicModelClient(model=service.model, temperature=service.temperature, max_tokens=service.max_tokens)
                with st.status("실행 중", expanded=True) as status:
                    trace = run_assistant(case, store, service, client, system_prompt, run_batch_id=RUNS_DIR_NAME,
                                          on_step=lambda s: st.write(f"{s.idx + 1}. {TOOL_KO.get(s.tool, s.tool)}"))
                    path = save_trace(trace, ROOT / cfg.get("runs_dir", "runs/"))
                    status.update(label=f"완료 · {len(trace.steps)}단계", state="complete")
                st.session_state["current"] = str(path)
                st.session_state["picked"] = path.name

            saved = saved_runs(ROOT / cfg.get("runs_dir", "runs/") / RUNS_DIR_NAME, service, criteria.version)
            if saved:
                st.markdown("### 저장된 실행")
                names = [p.name for p, _ in saved]
                labels = {p.name: lab for p, lab in saved}
                picked = st.session_state.get("picked")
                pick = st.selectbox(
                    f"지금 모델·프롬프트로 돌린 실행 {len(saved)}개 (최근 순)",
                    names,
                    index=names.index(picked) if picked in names else 0,
                    format_func=lambda n: labels[n],
                    key="saved_pick",
                )
                if pick != st.session_state.get("picked"):
                    st.session_state["picked"] = pick
                    st.session_state["current"] = str(next(p for p, _ in saved if p.name == pick))
                    st.rerun()

    current = st.session_state.get("current")
    trace = None
    if current and Path(current).exists():
        loaded = Trace.model_validate(json.loads(Path(current).read_text(encoding="utf-8")))
        sc = loaded.service_config
        if batch_mode or (sc.model == service.model and sc.prompt_version == service.prompt_version):
            trace = loaded
    if trace is None:
        st.title("추천 판정 시트")
        st.info("왼쪽에서 사용자와 질문을 입력하고 추천 실행을 누르세요.")
        return
    sc = trace.service_config

    st.title("추천 판정 시트")
    st.markdown(f"> **질문** · {trace.query or '-'}")
    st.caption(f"사용자 {trace.session_user_id} · {profile_text(store, trace.session_user_id)} · 모델 {sc.model} · 프롬프트 {sc.prompt_version}"
               f" · 종료 {trace.termination} · {len(trace.steps)}단계 · 실행 {trace.run_id[:8]}")

    left, right = st.columns([1, 1.15])
    with left:
        section_user(store, trace.session_user_id)
    with right:
        st.markdown("#### 최종 응답")
        with st.container(border=True):
            msg = trace.final.message if trace.final and trace.final.message else ""
            # "~"가 취소선으로 바뀌어 범위(99~100.5cm)가 지워지지 않도록 이스케이프
            st.markdown(msg.replace("~", "\\~") if msg else "_응답 없음_")
        sizes = rec_size(trace)
        fetched = {(s.arguments or {}).get("product_id") for s in trace.steps if s.tool == "get_product_reviews"}
        if not sizes:
            st.warning("추천 상품이 없습니다.")
        elif any(not store.get_product(pid) for pid in sizes):
            st.warning("추천 상품이 지금 데이터에 없습니다. 다른 데이터로 돌린 예전 실행일 수 있어요.")
        for pid, size in sizes.items():
            with st.container(border=True):
                section_product(store, pid, size, trace.session_user_id, pid in fetched)

    for pid, size in rec_size(trace).items():
        with st.container(border=True):
            if not {"get_user_profile", "get_user_interactions"} & {x.tool for x in trace.steps}:
                st.info("에이전트가 사용자 정보·구매 이력을 조회하지 않은 실행입니다. 선물처럼 다른 사람의 옷이면 "
                        "아래 표의 사용자 체형·이력 대신 질문에 나온 체형을 기준으로 판단하세요.")
            section_size_basis(store, pid, size, trace.session_user_id)
            section_reviews(store, pid)

    with st.container(border=True):
        section_steps(trace)
    with st.container(border=True):
        code = section_code_checks(store, trace)
    with st.container(border=True):
        section_judgment(trace, code, criteria)
    with st.container(border=True):
        section_discuss(store, trace, criteria)


if __name__ == "__main__":
    main()
