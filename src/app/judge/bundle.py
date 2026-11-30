"""판정 자료 묶음: 사람 판정 화면과 같은 자료를 JSON 하나로 묶는다.

들어가는 것: 질문, 사용자 정보와 구매 이력, 에이전트가 부른 도구와 결과,
최종 응답과 추천, 추천 상품의 상세·사이즈표·리뷰 전체, 1층 코드 검사 결과.
들어가지 않는 것: 숨은 정답(hidden_truth, *.full.json), 사람 판정 결과.
"""

from __future__ import annotations

import json
import re
from typing import Any

from app.integrations.data.store import DataStore
from app.schemas.case import Case
from app.schemas.trace import Trace
from app.services.l1 import L1_GATE, run_checks

MAX_STEP_RESULT_CHARS = 6000

# 비슷한 체형: 입을 사람과 몸무게 차이 이 값 이내 (v3.7). 키는 기장에만 영향을 주므로 범위에 넣지 않는다.
SIMILAR_WEIGHT_KG = 5
_CHANGE = re.compile(r"(\d{1,2})\s*(?:kg|키로|킬로)\s*(?:정도\s*)?(쪘|쪄|찐|늘었|늘어|불었|증가|빠졌|빠져|빠진|감량|줄었|줄어)")
_STATED = re.compile(r"(?:\d{3}\s*(?:cm)?\s*[/,]\s*)(\d{2,3})\s*(?:kg)?|(\d{2,3})\s*(?:kg|키로|킬로)(?!\s*(?:정도\s*)?(?:쪘|쪄|찐|늘|불|증가|빠|감량|줄))")


def wearer_weight(query: str, profile: dict[str, Any] | None) -> dict[str, Any]:
    """입을 사람의 몸무게. 질문에 체형(예: 160/48)이 적혀 있으면 그 값, 몸무게 변화(예: 5kg 쪘다)가 있으면 프로필에 반영."""
    base = (profile or {}).get("weight_kg")
    q = query or ""
    m = _STATED.search(q)
    if m:
        return {"weight_kg": float(m.group(1) or m.group(2)), "source": "질문에 적힌 몸무게"}
    c = _CHANGE.search(q)
    if c and base is not None:
        d = float(c.group(1)) * (1 if c.group(2)[0] in "쪘쪄찐늘불증" else -1)
        return {"weight_kg": float(base) + d, "source": f"프로필 {base}kg에 질문의 변화 {d:+g}kg 반영"}
    return {"weight_kg": base, "source": "프로필"}


def similar_body(reviewer_weight: Any, wearer: float | None) -> dict[str, Any]:
    if reviewer_weight is None or wearer is None:
        return {"weight_diff_kg": None, "similar_body": None}
    diff = float(reviewer_weight) - float(wearer)
    return {"weight_diff_kg": round(diff, 1), "similar_body": abs(diff) <= SIMILAR_WEIGHT_KG}

PRODUCT_FIELDS = (
    "product_id", "name", "brand", "category", "subcategory", "price", "colors", "fit",
    "material", "material_info", "details", "pattern", "season", "description",
    "rating", "review_count", "sizes", "size_chart", "size_chart_note",
)


def _dump(model) -> dict[str, Any]:
    if model is None:
        return {}
    data = model.model_dump()
    data.update(model.model_extra or {})
    return data


def _trim(value: Any) -> Any:
    text = json.dumps(value, ensure_ascii=False)
    if len(text) <= MAX_STEP_RESULT_CHARS:
        return value
    return text[:MAX_STEP_RESULT_CHARS] + " …(잘림)"


def recommended_sizes(trace: Trace) -> dict[str, str | None]:
    """product_id → size. final_answer 인자에 적힌 값을 쓴다."""
    sizes: dict[str, str | None] = {}
    for step in trace.steps:
        if step.tool == "final_answer":
            for r in (step.arguments or {}).get("recommendations") or []:
                if isinstance(r, dict) and r.get("product_id"):
                    sizes[str(r["product_id"])] = r.get("size")
    for r in (trace.final.recommendations if trace.final else []):
        sizes.setdefault(r.product_id, r.size)
    return sizes


def _user_block(store: DataStore, user_id: str | None) -> dict[str, Any]:
    user = store.get_user(user_id or "")
    purchases = []
    for i in sorted(store.interactions_for(user_id or ""), key=lambda x: x.timestamp or ""):
        idata = _dump(i)
        p = _dump(store.get_product(i.product_id))
        purchases.append({
            "date": (i.timestamp or "")[:10],
            "event_type": i.event_type,
            "product_id": i.product_id,
            "product_name": p.get("name"),
            "category": p.get("category"),
            "subcategory": p.get("subcategory"),
            "fit": p.get("fit"),
            "selected_size": i.selected_size,
            "rating": idata.get("rating"),
            "fit_feedback": idata.get("fit_feedback"),
            "fit_part": idata.get("fit_part"),
            "length_feedback": idata.get("length_feedback"),
            "size_measure": idata.get("size_measure") or (p.get("size_chart") or {}).get(i.selected_size or ""),
            "review_text": idata.get("review_text"),
        })
    return {
        "user_id": user_id,
        "profile": (_dump(user).get("profile") if user else None),
        "purchases": purchases,
    }


def _reviews(store: DataStore, product_id: str, wearer: float | None = None) -> list[dict[str, Any]]:
    rows = []
    for r in store.reviews:
        if r.product_id != product_id:
            continue
        d = _dump(r)
        rv = d.get("reviewer") or store.reviewer_info(r) or {}
        rows.append({
            "reviewer_height_cm": rv.get("height_cm"),
            "reviewer_weight_kg": rv.get("weight_kg"),
            **similar_body(rv.get("weight_kg"), wearer),
            "selected_size": rv.get("selected_size"),
            "rating": d.get("rating"),
            "size_survey": d.get("size_survey") or d.get("fit_feedback"),
            "length_survey": d.get("length_survey"),
            "text": d.get("text"),
        })
    return rows


def code_checks(store: DataStore, trace: Trace) -> dict[str, Any]:
    """1층 결과. 판정용 LLM은 이것을 다시 판정하지 않고, 2층에서 숫자를 볼 때 참고만 한다."""
    case = Case(case_id=trace.case_id or "UI", user_id=trace.session_user_id, query=trace.query or "",
                context_sources=["user_profile", "interaction_history"])
    try:
        verdicts = [v for v in run_checks(case, trace, store) if v.item_id in L1_GATE]
    except Exception as exc:  # 검사 오류가 판정 전체를 막지 않게
        return {"error": str(exc)}
    out: dict[str, Any] = {v.item_id: v.verdict for v in verdicts}
    unsure = [e for v in verdicts for e in v.evidence if str(e).startswith("확인 필요:")]
    if unsure:
        out["numbers_not_found"] = unsure
    return out


def build_bundle(store: DataStore, trace: Trace) -> dict[str, Any]:
    called = {s.tool for s in trace.steps}
    sizes = recommended_sizes(trace)
    user = _user_block(store, trace.session_user_id)
    wearer = wearer_weight(trace.query or "", user.get("profile"))
    products = []
    for pid, size in sizes.items():
        p = _dump(store.get_product(pid))
        products.append({
            **{k: p.get(k) for k in PRODUCT_FIELDS if k in p},
            "recommended_size": size,
            "reviews_fetched_by_agent": any(
                s.tool == "get_product_reviews" and (s.arguments or {}).get("product_id") == pid for s in trace.steps),
            "reviews_all": _reviews(store, pid, wearer["weight_kg"]),
        })
    return {
        "run_id": trace.run_id,
        "query": trace.query,
        "user": user,
        "wearer_for_similar_body": {
            **wearer,
            "rule": f"리뷰마다 similar_body가 코드로 계산돼 있다(몸무게 차이 {SIMILAR_WEIGHT_KG}kg 이내면 true). "
                    "비슷한 체형인지는 이 값을 따르고 직접 계산하지 않는다. 질문이 다른 사람(선물 등)이나 체형 변화를 말하는데 "
                    "source가 그것을 반영하지 못했으면 그 점을 판정 이유에 적는다.",
        },
        "agent_fetched_user_info": bool({"get_user_profile", "get_user_interactions"} & called),
        "agent_steps": [
            {"idx": s.idx, "tool": s.tool, "arguments": s.arguments, "result": _trim(s.result), "error": s.error}
            for s in trace.steps if s.tool != "final_answer"
        ],
        "termination": getattr(trace, "termination", None),
        "final_message": trace.final.message if trace.final else "",
        "recommendations": [{"product_id": k, "size": v} for k, v in sizes.items()],
        "recommended_products": products,
        "code_checks_L1": code_checks(store, trace),
    }
