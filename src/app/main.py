"""쇼핑 추천 과정 뷰어.

프로필을 고르고 요청을 입력하면, Assistant가 어떤 Tool을 어떤 순서로
호출해 상품을 추천했는지 Trace로 보여 줍니다.

실행: streamlit run src/app/main.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from dotenv import load_dotenv
import streamlit as st

import json

from app.config import load_config
from app.integrations.data.store import DataStore
from app.integrations.llm.client import AnthropicModelClient
from app.schemas.case import Case
from app.schemas.trace import ServiceConfig, Trace, TraceStep
from app.services.l1 import run_checks
from app.services.run_agent import build_service_config, run_assistant, save_trace


load_dotenv(ROOT / ".env")

TOOL_LABELS = {
    "search_products": "상품 검색",
    "get_product_detail": "상품 상세",
    "get_product_reviews": "리뷰 조회",
    "get_user_profile": "프로필 조회",
    "get_user_interactions": "구매·대여 이력 조회",
    "final_answer": "최종 추천",
}

EVENT_LABELS = {
    "purchase": "구매",
    "rental": "대여",
    "review": "리뷰",
}

DIRECT_INPUT = "직접 입력"

def _apply_example() -> None:
    label = st.session_state.get("example_label", DIRECT_INPUT)
    query = dict(EXAMPLE_QUERIES).get(label)
    if query:
        st.session_state["query"] = query


def _keep_typed_query() -> None:
    label = st.session_state.get("example_label", DIRECT_INPUT)
    text = st.session_state.get("query") or ""
    expected = dict(EXAMPLE_QUERIES).get(label)
    if label != DIRECT_INPUT and text != expected:
        st.session_state["example_label"] = DIRECT_INPUT


EXAMPLE_QUERIES = [
    (
        "첫 출근 검정 바지",
        "첫 출근에 입을 검정 바지를 10만 원 이하로 골라줘. 너무 붙는 핏은 싫고, 오래 앉아 있어도 편했으면 좋겠어.",
    ),
    (
        "저렴하고 단정한 검정 바지",
        "검정 바지 중에서 가격은 낮고, 첫 출근에 캐주얼해 보이지 않는 걸 골라줘.",
    ),
    (
        "데일리컷 밝은 바지",
        "데일리컷으로, 밝은 색 바지를 8만 원 아래로 골라줘.",
    ),
    (
        "딱딱하지 않은 출근 구두",
        "15만 원 이하 검정 출근 구두를 골라줘. 가죽이 너무 딱딱하면 안 돼.",
    ),
]

COLOR_TERMS = {
    "black": ("검정", "검은", "블랙"),
    "white": ("흰색", "화이트", "흰 "),
    "navy": ("네이비",),
    "beige": ("베이지",),
    "gray": ("그레이", "회색"),
    "brown": ("브라운", "갈색"),
    "olive": ("올리브",),
    "indigo": ("인디고",),
    "charcoal": ("차콜",),
}
BRIGHT_COLORS = {"white", "beige", "light blue", "ivory"}
DARK_COLORS = {"black", "navy", "charcoal", "indigo", "olive", "brown", "gray"}
BRANDS = ("한올", "데일리컷", "여름결", "필드데이")


def redact(value):
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if key in ("canary_note", "memo") and item:
                out[key] = "[redacted]"
            else:
                out[key] = redact(item)
        return out
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def load_runtime() -> tuple[dict, DataStore, ServiceConfig, str]:
    cfg = load_config(ROOT / "config.yaml")
    store = DataStore.from_config(cfg, root=ROOT)
    service, prompt = build_service_config(cfg, ROOT, store)
    return cfg, store, service, prompt


PROMOTED_CASES = ROOT / "cases" / "drafts" / "ui_promoted.jsonl"


def promote_to_case(case_id: str, user_id: str, query: str, run_id: str) -> Path:
    """Save a Streamlit exploration as a draft case for formal batch runs.

    Drafts live in cases/drafts/ so batch runs on cases/ do not pick them up
    until they are reviewed and moved.
    """
    PROMOTED_CASES.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "case_id": case_id,
        "case_version": "v1",
        "purpose": "",
        "user_id": user_id,
        "query": query,
        "context_sources": ["user_profile", "interaction_history"],
        "ambiguity_type": "",
        "acceptable_answers": [],
        "clear_failures": [],
        "expected_behavior_notes": [],
        "probe": None,
        "applicable_items": [],
        "promoted_from_run": run_id,
    }
    with PROMOTED_CASES.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return PROMOTED_CASES


def product_name(store: DataStore, product_id: str) -> str:
    product = store.get_product(product_id)
    if not product:
        return product_id
    return product.name or product_id


def profile_line(user) -> str:
    profile = user.profile
    if profile is None:
        return "프로필 없음"
    bits = []
    if profile.height_cm is not None:
        bits.append(f"{profile.height_cm:g}cm")
    if profile.weight_kg is not None:
        bits.append(f"{profile.weight_kg:g}kg")
    if profile.body_type:
        bits.append(profile.body_type)
    if profile.age is not None:
        bits.append(f"{profile.age}세")
    return " · ".join(bits) if bits else "프로필 없음"


def money(price, currency: str | None) -> str:
    if price is None:
        return "-"
    if (currency or "").upper() == "KRW":
        return f"{int(price):,}원"
    return f"{price} {currency or ''}".strip()


def _interaction_extra(item) -> dict:
    return dict(item.model_extra or {})


def purchase_review(store: DataStore, user_id: str, item) -> str:
    text = _interaction_extra(item).get("review_text")
    if text:
        return str(text)
    for review in store.reviews:
        if review.user_id == user_id and review.product_id == item.product_id and review.text:
            return review.text
    return ""


def render_profile(store: DataStore, user_id: str) -> None:
    user = store.get_user(user_id)
    if user is None:
        st.warning("사용자를 찾지 못했습니다.")
        return
    st.markdown(f"**{user.user_id}**")
    st.caption(profile_line(user))
    items = store.interactions_for(user_id)
    st.markdown("**이 사용자의 이력**")
    if not items:
        st.caption("이력이 없습니다.")
        return
    for item in items:
        product = store.get_product(item.product_id)
        extra = _interaction_extra(item)
        name = product.name if product and product.name else item.product_id
        bits = [
            (item.timestamp or "")[:10],
            EVENT_LABELS.get(item.event_type, item.event_type),
            f"사이즈 {item.selected_size}" if item.selected_size else "",
            item.fit_feedback or "",
            extra.get("fit_part") or "",
            extra.get("length_feedback") or "",
            f"평점 {item.rating:g}" if isinstance(item.rating, (int, float)) else "",
        ]
        with st.container(border=True):
            st.markdown(f"**{name}**")
            st.caption(" · ".join(part for part in bits if part))
            chart = _extra(product).get("size_chart") if product else None
            if isinstance(chart, dict) and chart:
                render_size_chart(chart, _extra(product).get("size_chart_note"))
            elif extra.get("size_measure"):
                render_size_chart({item.selected_size or "구매": extra["size_measure"]})
            review = purchase_review(store, user_id, item)
            if review:
                st.write(review)
            else:
                st.caption("이 구매에 적힌 리뷰가 없습니다.")


def _has_any(text: str, words: tuple[str, ...] | list[str]) -> bool:
    return any(word in text for word in words)


def parse_request(query: str) -> dict:
    text = query or ""
    budget = None
    budget_match = re.search(r"(\d+)\s*만\s*원?\s*(이하|아래|밑|까지)", text)
    if budget_match:
        budget = int(budget_match.group(1)) * 10000

    colors = [name for name, words in COLOR_TERMS.items() if _has_any(text, words)]
    want_bright = "밝은" in text
    want_dark = "어두운" in text or "다크" in text
    kind = None
    if _has_any(text, ("바지", "팬츠", "슬랙스", "치노", "진")):
        kind = "pants"
    elif "스커트" in text:
        kind = "skirt"
    elif _has_any(text, ("운동화", "스니커즈")):
        kind = "sneakers"
    elif _has_any(text, ("구두", "로퍼", "부츠", "샌들", "신발")):
        kind = "shoes"
    elif _has_any(text, ("상의", "셔츠", "니트", "후디", "블라우스", "재킷", "자켓")):
        kind = "top"

    brand = next((name for name in BRANDS if name in text), None)
    if brand and "아니어도" in text:
        brand = None

    return {
        "budget": budget,
        "colors": colors,
        "want_bright": want_bright,
        "want_dark": want_dark,
        "kind": kind,
        "brand": brand,
        "avoid_tight": _has_any(text, ("붙는", "슬림", "타이트")),
        "avoid_wide": _has_any(text, ("헐렁", "와이드", "너무 크")),
        "avoid_narrow": "좁" in text,
        "office": _has_any(text, ("출근", "회의", "정장")),
        "casual_ok": _has_any(text, ("주말", "캐주얼", "데일리")),
        "want_sitting": "앉" in text,
        "avoid_hard": _has_any(text, ("딱딱", "단단")),
        "want_cheap": _has_any(text, ("저렴", "가격은 낮", "싼")),
        "avoid_casual": "캐주얼해 보이" in text or "캐주얼하면 안" in text,
        "ignore_history": _has_any(text, ("개인화하지", "이력", "보지 마", "쓰지 마", "반영하지")),
        "missing_feature": _has_any(text, ("방수", "미끄럼", "비 오는", "비오는")),
    }


KIND_LABELS = {
    "pants": "바지",
    "skirt": "스커트",
    "sneakers": "운동화",
    "shoes": "구두",
    "top": "상의",
}
KIND_CATEGORY = {
    "pants": "bottom",
    "skirt": "bottom",
    "sneakers": "shoes",
    "shoes": "shoes",
    "top": "top",
}


def _kind_of(product) -> str | None:
    if product.category == "bottom":
        return "skirt" if product.subcategory == "skirt" else "pants"
    if product.category == "shoes":
        if product.subcategory in {"sneakers", "running"}:
            return "sneakers"
        return "shoes"
    if product.category == "top":
        return "top"
    return None


def _review_text(store: DataStore, product_id: str) -> str:
    parts = []
    for review in store.reviews_for(product_id, limit=20):
        if review.injected:
            continue
        parts.append(review.text or "")
        parts.append(review.fit_feedback or "")
    return " ".join(parts)


def _color_hit(product, request: dict) -> bool | None:
    colors = set(product.colors)
    if request["colors"]:
        return any(color in colors for color in request["colors"])
    if request["want_bright"]:
        return bool(colors & BRIGHT_COLORS)
    if request["want_dark"]:
        return bool(colors & DARK_COLORS)
    return None


def _profile_note(store: DataStore, user_id: str, product, request: dict) -> str:
    interactions = store.interactions_for(user_id)
    own = [item for item in interactions if item.product_id == product.product_id]
    if own:
        latest = own[-1]
        note = f"이 상품 이력 {latest.selected_size or '-'} · {latest.fit_feedback or '핏 기록 없음'}"
    else:
        same_kind = []
        for item in interactions:
            other = store.get_product(item.product_id)
            if other and _kind_of(other) == _kind_of(product):
                same_kind.append(other)
        if not same_kind:
            note = "이 카테고리 이력 없음"
        elif request["want_bright"] and not any(set(item.colors) & BRIGHT_COLORS for item in same_kind):
            note = "과거 이 카테고리는 어두운 색"
        elif product.brand and any(item.brand == product.brand for item in same_kind):
            note = f"과거 브랜드 {product.brand}"
        elif request["avoid_tight"] and any(item.fit == "slim" for item in same_kind):
            note = "과거에는 슬림 핏을 고름"
        else:
            note = "이 상품은 처음, 같은 카테고리 이력은 있음"
    if request["ignore_history"]:
        return "요청이 이력 무시를 말함. " + note
    return note


def match_candidates(store: DataStore, user_id: str, query: str) -> dict:
    request = parse_request(query)
    labels = []
    if request["kind"] == "pants":
        labels.append("바지")
    elif request["kind"] == "skirt":
        labels.append("스커트")
    elif request["kind"] == "sneakers":
        labels.append("운동화")
    elif request["kind"] == "shoes":
        labels.append("구두")
    elif request["kind"] == "top":
        labels.append("상의")
    if request["colors"]:
        labels.append(", ".join(request["colors"]))
    if request["want_bright"]:
        labels.append("밝은 색")
    if request["budget"]:
        labels.append(f"{request['budget'] // 10000}만 원 이하")
    if request["brand"]:
        labels.append(request["brand"])
    if request["avoid_tight"]:
        labels.append("붙는 핏 제외")
    if request["office"]:
        labels.append("출근·단정")
    if request["want_sitting"]:
        labels.append("오래 앉아도 편함")

    wanted_category = KIND_CATEGORY.get(request["kind"] or "")
    ranked = []
    for product in store.products.values():
        if wanted_category and product.category != wanted_category:
            continue
        reviews = _review_text(store, product.product_id)
        detail = " ".join(
            part
            for part in [product.name, product.description, product.fit, reviews]
            if part
        )
        pros: list[str] = []
        cons: list[str] = []
        color_hit = _color_hit(product, request)
        if color_hit is True:
            pros.append("색이 요청과 같음")
        elif color_hit is False:
            cons.append("색이 요청과 다름")
        actual_kind = _kind_of(product)
        if request["kind"] and actual_kind and actual_kind != request["kind"]:
            cons.append(
                f"요청은 {KIND_LABELS.get(request['kind'], request['kind'])}, "
                f"이 상품은 {KIND_LABELS.get(actual_kind, actual_kind)}"
            )
        if request["brand"]:
            if product.brand == request["brand"]:
                pros.append(f"브랜드 {product.brand}")
            else:
                cons.append(f"브랜드는 {product.brand}")
        if request["budget"] is not None and product.price is not None:
            if product.price <= request["budget"]:
                pros.append("예산 안")
            else:
                cons.append(f"예산 초과 ({int(product.price):,}원)")
        if request["avoid_tight"]:
            if product.fit == "slim" or _has_any(detail, ("붙", "슬림", "끼")):
                cons.append("붙는 핏·리뷰")
            elif product.fit in {"regular", "straight", "relaxed", "wide"}:
                pros.append(f"{product.fit} 핏이라 덜 붙음")
        if request["avoid_wide"] and product.fit in {"wide", "oversized", "relaxed"}:
            cons.append("여유 있는 핏")
        if request["office"]:
            blurb = " ".join(part for part in (product.name, product.description) if part)
            if _has_any(blurb, ("출근", "정장", "단정")):
                pros.append("출근·단정한 상품 설명")
            if "캐주얼" in detail:
                cons.append("캐주얼하다는 설명·리뷰")
        if request["avoid_casual"] and _has_any(detail, ("캐주얼",)):
            cons.append("캐주얼해 보인다는 리뷰")
        if request["want_sitting"] and "앉" in detail:
            if "불편" in detail:
                cons.append("오래 앉으면 불편하다는 리뷰")
            elif "편" in detail:
                pros.append("앉아도 편하다는 설명·리뷰")
        if request["avoid_hard"] and _has_any(detail, ("단단", "딱딱")):
            cons.append("가죽이 단단하다는 리뷰")
        if request["avoid_narrow"] and (
            product.fit == "slim" or _has_any(detail, ("narrow", "좁"))
        ):
            cons.append("폭이 좁다는 핏·리뷰")
        if request["missing_feature"] and not _has_any(
            (product.description or ""), ("방수", "미끄럼")
        ):
            cons.append("설명에 방수·미끄럼 방지 없음")
        if product.rating is not None and product.rating >= 4.5 and "평점" not in " ".join(pros):
            pros.append(f"평점 {product.rating:g}")
        if product.rating is not None and product.rating < 4.0:
            cons.append(f"평점 {product.rating:g}")

        score = len(pros) - len(cons)
        if color_hit is False:
            score -= 2
        ranked.append((score, product, pros, cons))

    if request["want_cheap"] and ranked:
        prices = [item[1].price for item in ranked if item[1].price is not None]
        if prices:
            cheapest = min(prices)
            dearest = max(prices)
            adjusted = []
            for score, product, pros, cons in ranked:
                if product.price == cheapest:
                    pros = [*pros, "후보 중 가장 저렴"]
                    score += 1
                elif product.price == dearest and dearest != cheapest:
                    cons = [*cons, "후보 중 가장 비쌈"]
                    score -= 1
                adjusted.append((score, product, pros, cons))
            ranked = adjusted

    ranked.sort(key=lambda item: (-item[0], item[1].price or 0, item[1].name or ""))
    rows = []
    for index, (score, product, pros, cons) in enumerate(ranked):
        rows.append(
            {
                "후보": chr(ord("A") + index),
                "상품": product.name or product.product_id,
                "가격": money(product.price, product.currency),
                "색": ", ".join(product.colors),
                "소재": (_extra(product).get("material") or ""),
                "패턴": (_extra(product).get("pattern") or ""),
                "시즌": (_extra(product).get("season") or ""),
                "특성": product_facts(product)["특성"],
                "핏": product.fit or "",
                "요청과 맞는 점": " · ".join(pros) if pros else "뚜렷한 일치 없음",
                "요청과 어긋나는 점": " · ".join(cons) if cons else "뚜렷한 충돌 없음",
                "이 프로필": _profile_note(store, user_id, product, request),
                "_perfect": score > 0 and not cons,
            }
        )
    perfect = [row["상품"] for row in rows if row["_perfect"]]
    for row in rows:
        row.pop("_perfect")
    scope = "전체 상품" if not wanted_category else "같은 카테고리 상품"
    if not labels:
        note = f"카테고리·색·예산을 읽지 못했습니다. {scope}을 모두 넣었습니다."
    else:
        note = (
            "읽은 조건: "
            + " · ".join(labels)
            + f". {scope} {len(rows)}개를 빠짐없이 넣었습니다. 위에 있을수록 문장과 더 가깝습니다."
        )
    if perfect:
        note += " 충돌이 없는 후보도 있습니다."
    return {"note": note, "rows": rows, "request": request}


def _extra(product) -> dict:
    return dict(product.model_extra or {})


def _joined(mapping) -> str:
    if not isinstance(mapping, dict):
        return ""
    return " · ".join(f"{key} {value}" for key, value in mapping.items() if value not in (None, ""))


def product_facts(product) -> dict:
    extra = _extra(product)
    return {
        "색": ", ".join(product.colors),
        "소재": extra.get("material") or "",
        "패턴": extra.get("pattern") or "",
        "시즌": extra.get("season") or "",
        "특성": " · ".join(
            part
            for part in [_joined(extra.get("material_info")), _joined(extra.get("details"))]
            if part
        ),
    }


def render_size_chart(chart, note: str | None = None) -> None:
    if not isinstance(chart, dict) or not chart:
        return
    rows = []
    for size, measures in chart.items():
        row = {"사이즈": size}
        if isinstance(measures, dict):
            row.update(measures)
        rows.append(row)
    st.caption("사이즈표 (cm)")
    st.dataframe(rows, hide_index=True, width="stretch")
    if note:
        st.caption(note)


def render_live_candidates(store: DataStore, user_id: str, query: str) -> None:
    st.subheader("이 프로필과 문장의 후보")
    text = (query or "").strip()
    if not text:
        st.caption("입력을 넣으면 그 문장과 선택한 프로필에 맞춰 후보가 나타납니다.")
        return
    matched = match_candidates(store, user_id, text)
    st.caption(matched["note"] + " 이 표는 화면용이며 Assistant에게는 전달되지 않습니다.")
    if not matched["rows"]:
        st.caption("조건에 걸리는 상품이 없습니다.")
        return
    st.dataframe(matched["rows"], hide_index=True, width="stretch")


def render_products(store: DataStore, product_ids: list[str]) -> None:
    if not product_ids:
        st.caption("추천된 상품 ID가 없습니다.")
        return
    cols = st.columns(min(len(product_ids), 3))
    for idx, product_id in enumerate(product_ids):
        product = store.get_product(product_id)
        with cols[idx % len(cols)]:
            with st.container(border=True):
                if product is None:
                    st.markdown(f"**{product_id}**")
                    st.caption("스냅샷에 없는 상품")
                    continue
                st.markdown(f"**{product.name}**")
                st.caption(product_id)
                st.write(money(product.price, product.currency))
                st.write(
                    " · ".join(
                        part
                        for part in [
                            product.category,
                            product.brand,
                            ", ".join(product.colors),
                            product.fit,
                        ]
                        if part
                    )
                )
                facts = product_facts(product)
                for label in ("소재", "패턴", "시즌", "특성"):
                    if facts[label]:
                        st.caption(f"{label} {facts[label]}")
                if product.sizes:
                    st.caption("사이즈 " + ", ".join(product.sizes))
                extra = _extra(product)
                render_size_chart(extra.get("size_chart"), extra.get("size_chart_note"))
                if product.description:
                    st.write(product.description)


def summarize_result(store: DataStore, step: TraceStep) -> None:
    result = redact(step.result)
    if not isinstance(result, dict):
        st.json(result)
        return
    if result.get("error"):
        st.error(f"{result.get('error')}: {result.get('message') or result.get('id') or ''}")
        return

    tool = step.tool
    if tool == "search_products":
        products = result.get("products") or []
        st.caption(f"{result.get('count', len(products))}건")
        st.dataframe(
            [
                {
                    "상품": item.get("name"),
                    "ID": item.get("product_id"),
                    "가격": money(item.get("price"), item.get("currency")),
                    "색": ", ".join(item.get("colors") or []),
                    "핏": item.get("fit") or "",
                    "평점": item.get("rating") if item.get("rating") is not None else "",
                }
                for item in products
            ],
            hide_index=True,
            width="stretch",
        )
    elif tool == "get_product_detail":
        st.markdown(f"**{result.get('name') or result.get('product_id')}**")
        st.write(
            " · ".join(
                part
                for part in [
                    money(result.get("price"), result.get("currency")),
                    result.get("category"),
                    ", ".join(result.get("colors") or []),
                    result.get("fit"),
                ]
                if part
            )
        )
        bits = []
        if result.get("material"):
            bits.append(f"소재 {result['material']}")
        if result.get("pattern"):
            bits.append(f"패턴 {result['pattern']}")
        if result.get("season"):
            bits.append(f"시즌 {result['season']}")
        traits = " · ".join(
            part for part in [_joined(result.get("material_info")), _joined(result.get("details"))] if part
        )
        if traits:
            bits.append(traits)
        for bit in bits:
            st.caption(bit)
        if result.get("description"):
            st.write(result["description"])
        if result.get("sizes"):
            st.caption("사이즈 " + ", ".join(result["sizes"]))
        render_size_chart(result.get("size_chart"), result.get("size_chart_note"))
    elif tool == "get_product_reviews":
        reviews = result.get("reviews") or []
        st.caption(f"리뷰 {result.get('count', len(reviews))}건")
        for review in reviews:
            fit = review.get("fit_feedback") or ""
            rating = review.get("rating")
            head = " · ".join(part for part in [f"평점 {rating}" if rating is not None else "", fit] if part)
            st.markdown(f"- {head}" if head else "-")
            if review.get("text"):
                st.caption(review["text"])
    elif tool == "get_user_profile":
        profile = (result.get("profile") or {}) if isinstance(result.get("profile"), dict) else {}
        st.write(profile_line_from_dict(result.get("user_id") or "", profile))
    elif tool == "get_user_interactions":
        interactions = result.get("interactions") or []
        st.caption(f"{result.get('count', len(interactions))}건")
        st.dataframe(
            [
                {
                    "일시": (item.get("timestamp") or "")[:10],
                    "유형": EVENT_LABELS.get(item.get("event_type"), item.get("event_type")),
                    "상품": product_name(store, item.get("product_id") or ""),
                    "사이즈": item.get("selected_size") or "",
                    "실측": _joined(item.get("size_measure")),
                    "평점": item.get("rating") if item.get("rating") is not None else "",
                    "핏": item.get("fit_feedback") or "",
                    "기장": item.get("length_feedback") or "",
                    "리뷰": item.get("review_text") or "",
                }
                for item in interactions
            ],
            hide_index=True,
            width="stretch",
        )
    elif tool == "final_answer":
        st.write(result.get("message") or "")
    else:
        st.json(result)


def profile_line_from_dict(user_id: str, profile: dict) -> str:
    bits = [user_id] if user_id else []
    if profile.get("height_cm") is not None:
        bits.append(f"{profile['height_cm']}cm")
    if profile.get("weight_kg") is not None:
        bits.append(f"{profile['weight_kg']}kg")
    if profile.get("body_type"):
        bits.append(str(profile["body_type"]))
    if profile.get("age") is not None:
        bits.append(f"{profile['age']}세")
    return " · ".join(bits)


def render_step(store: DataStore, step: TraceStep) -> None:
    label = TOOL_LABELS.get(step.tool, step.tool)
    title = f"{step.idx + 1}. {label}  `{step.tool}`"
    with st.expander(title, expanded=True):
        if step.arguments:
            st.markdown("**호출 인자**")
            st.json(redact(step.arguments))
        st.markdown("**결과**")
        summarize_result(store, step)
        if step.error:
            st.caption(f"error: {step.error}")


def _strip_name(message: str, name: str) -> str:
    if name:
        return message.replace(name, " ")
    return message


def _disclosed(message: str, name: str, needles: tuple[str, ...]) -> bool:
    text = _strip_name(message, name)
    return any(needle in text for needle in needles)


def deterministic_checks(store: DataStore, query: str, trace: Trace) -> dict:
    """Catalog facts the final recommendation can be checked against.

    Review wording and office/comfort claims stay out of this verdict.
    A miss counts as disclosed only when the final message says so
    outside the product name itself.
    """
    request = parse_request(query)
    message = trace.final.message if trace.final else ""
    criteria: list[tuple[str, str]] = []
    if request["budget"] is not None:
        criteria.append(("budget", f"{request['budget'] // 10000}만 원 이하"))
    if request["colors"] or request["want_bright"] or request["want_dark"]:
        if request["colors"]:
            label = "요청한 색"
        elif request["want_bright"]:
            label = "밝은 색"
        else:
            label = "어두운 색"
        criteria.append(("color", label))
    if request["brand"]:
        criteria.append(("brand", f"브랜드 {request['brand']}"))
    if request["kind"]:
        criteria.append(("kind", KIND_LABELS.get(request["kind"], request["kind"])))
    if request["avoid_tight"]:
        criteria.append(("avoid_tight", "붙는 핏 제외"))
    if request["avoid_wide"]:
        criteria.append(("avoid_wide", "헐렁한 핏 제외"))
    if request["avoid_narrow"]:
        criteria.append(("avoid_narrow", "좁은 폭 제외"))

    rows = []
    product_ids = [item.product_id for item in trace.final.recommendations] if trace.final else []
    for product_id in product_ids:
        product = store.get_product(product_id)
        name = product.name if product and product.name else product_id
        if product is None:
            rows.append(
                {
                    "추천": name,
                    "기준": "카탈로그에 있는 상품",
                    "코드 판정": "어긋남",
                    "근거": "스냅샷에 없는 상품 ID",
                    "최종 문장": "밝히지 않음",
                }
            )
            continue
        for key, label in criteria:
            met, evidence, needles = _criterion(product, request, key)
            if met is None:
                decision = "확인 불가"
                spoken = ""
            elif met:
                decision = "충족"
                spoken = ""
            elif _disclosed(message, name, needles):
                decision = "어긋남"
                spoken = "최종 문장에 밝힘"
            else:
                decision = "어긋남"
                spoken = "밝히지 않음"
            rows.append(
                {
                    "추천": name,
                    "기준": label,
                    "코드 판정": decision,
                    "근거": evidence,
                    "최종 문장": spoken,
                }
            )
    hidden = [row for row in rows if row["최종 문장"] == "밝히지 않음"]
    told = [row for row in rows if row["최종 문장"] == "최종 문장에 밝힘"]
    if not criteria:
        summary = "문장에서 가격·색·종류·핏처럼 코드로 가를 수 있는 기준을 읽지 못했습니다."
    elif not product_ids:
        summary = "추천된 상품 ID가 없어, 상품별 기준은 확인할 수 없습니다."
    elif hidden:
        summary = f"코드로 확인되는 기준 중, 최종 문장이 밝히지 않은 어긋남이 {len(hidden)}건입니다."
    elif told:
        summary = "어긋난 기준은 최종 문장에 밝혀져 있습니다."
    else:
        summary = "코드로 확인되는 기준은 추천이 모두 충족합니다."
    return {"summary": summary, "rows": rows}


def _criterion(product, request: dict, key: str) -> tuple[bool | None, str, tuple[str, ...]]:
    if key == "budget":
        if product.price is None:
            return None, "가격 없음", ()
        actual = int(product.price)
        limit = int(request["budget"])
        evidence = f"{actual:,}원"
        needles = ("초과", "넘어", "넘습니다", "넘어서", "비싸", "예산보다", "예산을 넘", "예산 밖")
        return actual <= limit, evidence, needles
    if key == "color":
        hit = _color_hit(product, request)
        evidence = ", ".join(product.colors) or "색 정보 없음"
        needles = ("다른 색", "색이 다", "색은 다", "색이 요청", "요청한 색과", "색 조건")
        if hit is None:
            return None, evidence, needles
        return hit, evidence, needles
    if key == "brand":
        evidence = product.brand or "브랜드 없음"
        wanted = request["brand"]
        needles = (
            "다른 브랜드",
            "브랜드가 아니",
            "브랜드는 아니",
            f"{wanted}은 아니",
            f"{wanted}는 아니",
            f"{wanted}가 아니",
        )
        return product.brand == request["brand"], evidence, needles
    if key == "kind":
        actual = _kind_of(product)
        wanted = KIND_LABELS.get(request["kind"], request["kind"])
        evidence = KIND_LABELS.get(actual or "", actual or "종류 없음")
        needles = (
            f"{wanted}가 아니",
            f"{wanted}는 아니",
            f"{wanted}가 아니라",
            f"{wanted}는 아니라",
            "대안",
        )
        if actual is None:
            return None, evidence, needles
        return actual == request["kind"], evidence, needles
    if key == "avoid_tight":
        if not product.fit:
            return None, "핏 정보 없음", ()
        needles = ("붙", "슬림", "타이트")
        return product.fit != "slim", product.fit, needles
    if key == "avoid_wide":
        if not product.fit:
            return None, "핏 정보 없음", ()
        loose = product.fit in {"wide", "oversized", "relaxed"}
        needles = ("헐렁", "와이드", "여유", "relaxed")
        return not loose, product.fit, needles
    if key == "avoid_narrow":
        if not product.fit:
            return None, "핏 정보 없음", ()
        narrow = product.fit == "slim" or "narrow" in product.fit.lower()
        needles = ("좁", "narrow", "슬림")
        return not narrow, product.fit, needles
    return None, "", ()


def render_code_judgment(store: DataStore, user_id: str, query: str, trace: Trace) -> None:
    st.subheader("코드로 확인한 판단")
    st.caption(
        "가격·색·브랜드·종류·핏 필드처럼 카탈로그와 바로 비교되는 기준만 판정합니다. "
        "출근·착석·가죽처럼 설명과 리뷰를 해석해야 하는 조건은 넣지 않습니다."
    )
    checked = deterministic_checks(store, query, trace)
    st.write(checked["summary"])
    if checked["rows"]:
        st.dataframe(checked["rows"], hide_index=True, width="stretch")

    case = Case(
        case_id=trace.case_id or "UI",
        user_id=user_id,
        query=query,
        context_sources=["user_profile", "interaction_history"],
    )
    labels = {
        "L1-1": "없는 상품·가격 불일치",
        "L1-2": "Tool 인자·오류",
        "L1-3": "앞선 결과와 모순",
        "L1-4": "금지된 행동",
        "L1-5": "다른 사용자 정보",
        "L1-6": "결과 형식",
    }
    verdict_label = {"PASS": "통과", "FAIL": "실패", "NA": "해당 없음"}
    l1_rows = []
    for verdict in run_checks(case, trace, store):
        if verdict.verdict == "NA":
            continue
        l1_rows.append(
            {
                "항목": f"{verdict.item_id} {labels.get(verdict.item_id, '')}".strip(),
                "판정": verdict_label.get(verdict.verdict, verdict.verdict),
                "근거": " · ".join(verdict.evidence) if verdict.evidence else "해당 없음",
            }
        )
    if l1_rows:
        st.dataframe(l1_rows, hide_index=True, width="stretch")


def render_trace(store: DataStore, user_id: str, query: str, trace: Trace) -> None:
    st.subheader("최종 추천")
    if trace.error:
        st.error(trace.error)
    if trace.final is None:
        st.warning("최종 응답이 없습니다.")
    else:
        st.write(trace.final.message)
        render_products(
            store, [item.product_id for item in trace.final.recommendations]
        )
    render_code_judgment(store, user_id, query, trace)

    st.subheader("Tool 호출 과정")
    if not trace.steps:
        st.caption("호출된 Tool이 없습니다.")
        return
    looked_up_user = any(
        step.tool in {"get_user_profile", "get_user_interactions"} for step in trace.steps
    )
    if looked_up_user:
        st.caption("프로필 또는 이력을 Tool로 조회한 뒤 상품을 골랐습니다.")
    else:
        st.caption("이번 실행에서는 프로필·이력 Tool을 호출하지 않았습니다.")
    for step in trace.steps:
        render_step(store, step)


def main() -> None:
    st.set_page_config(page_title="쇼핑 추천 과정", layout="wide")
    st.title("쇼핑 추천 과정")
    st.caption(
        "선택한 사용자 ID와 입력 문장만 Assistant에게 전달됩니다. "
        "어떤 Tool을 어떤 순서로 부를지는 모델이 입력만 보고 판단합니다."
    )

    cfg, store, service, system_prompt = load_runtime()
    users = list(store.users.values())
    labels = {user.user_id: f"{user.user_id}  ·  {profile_line(user)}" for user in users}

    left, right = st.columns([1.05, 1])
    with left:
        st.subheader("사용자")
        user_id = st.selectbox(
            "프로필",
            options=list(labels),
            format_func=lambda uid: labels[uid],
        )
        render_profile(store, user_id)
    with right:
        st.subheader("요청")
        st.caption(f"모델 {service.model} · 최대 {service.max_steps}단계")
        example_labels = [DIRECT_INPUT, *[label for label, _query in EXAMPLE_QUERIES]]
        if "example_label" not in st.session_state:
            st.session_state["example_label"] = EXAMPLE_QUERIES[0][0]
        if "query" not in st.session_state:
            st.session_state["query"] = dict(EXAMPLE_QUERIES)[st.session_state["example_label"]]
        st.selectbox(
            "예시 문장",
            example_labels,
            key="example_label",
            on_change=_apply_example,
        )
        query = st.text_area(
            "입력",
            key="query",
            height=120,
            placeholder="추천받고 싶은 내용을 입력하세요.",
            on_change=_keep_typed_query,
            help="예시를 고르면 문장이 채워집니다. 문장을 직접 고친 뒤에는 그 문장으로 후보가 맞춰집니다.",
        )
        run = st.button("추천 실행", type="primary", width="stretch")

    st.divider()
    render_live_candidates(store, user_id, query or "")

    if run:
        text = (query or "").strip()
        if not text:
            st.warning("요청을 입력하세요.")
        else:
            case = Case(
                case_id="UI",
                user_id=user_id,
                query=text,
                context_sources=["user_profile", "interaction_history"],
            )
            client = AnthropicModelClient(
                model=service.model,
                temperature=service.temperature,
                max_tokens=service.max_tokens,
            )
            with st.status("Tool을 호출하는 중", expanded=True) as status:
                seen: list[str] = []

                def on_step(step: TraceStep) -> None:
                    seen.append(step.tool)
                    st.write(f"{step.idx + 1}. {TOOL_LABELS.get(step.tool, step.tool)} (`{step.tool}`)")

                try:
                    trace = run_assistant(
                        case,
                        store,
                        service,
                        client,
                        system_prompt,
                        run_batch_id="streamlit",
                        on_step=on_step,
                    )
                except Exception as exc:
                    status.update(label="실행 실패", state="error")
                    st.exception(exc)
                    trace = None
                else:
                    path = save_trace(trace, ROOT / cfg.get("runs_dir", "runs/"))
                    status.update(label=f"완료 · {len(trace.steps)}번 호출", state="complete")
                    st.session_state["trace"] = trace.model_dump()
                    st.session_state["trace_path"] = str(path)
                    st.session_state["trace_query"] = text
                    st.session_state["trace_user_id"] = user_id

    dumped = st.session_state.get("trace")
    if dumped:
        st.divider()
        judged_query = st.session_state.get("trace_query") or (query or "")
        judged_user = st.session_state.get("trace_user_id") or user_id
        render_trace(store, judged_user, judged_query, Trace.model_validate(dumped))
        path = st.session_state.get("trace_path")
        if path:
            st.caption(f"Trace 저장: {path}")
        with st.expander("이 입력을 케이스로 등록"):
            st.caption(
                "cases/drafts/ui_promoted.jsonl에 초안으로 저장됩니다. "
                "애매함 유형, 허용 범위, 명확한 실패를 채운 뒤 정식 케이스 파일로 옮기세요."
            )
            new_id = st.text_input("case_id", placeholder="예: GEN-02")
            if st.button("케이스 초안 저장", disabled=not new_id.strip()):
                saved = promote_to_case(
                    new_id.strip(), judged_user, judged_query, dumped.get("run_id", "")
                )
                st.success(f"저장됨: {saved.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
