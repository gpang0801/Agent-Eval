"""False-positive / true-positive tests for the T2 L1 rule fixes."""

from __future__ import annotations

from pathlib import Path

import pytest

from eval.checks.l1_fabrication import check_l1_fabrication, extract_prices
from eval.checks.l1_tool_use import check_l1_tool_use
from eval.data_store import DataStore
from eval.schemas import Case, ServiceConfig, Trace

ROOT = Path(__file__).resolve().parents[1]
MISSING = "SYN_MISSING_999"


@pytest.fixture(scope="module")
def store() -> DataStore:
    return DataStore.from_paths(
        ROOT / "data/products.json",
        ROOT / "data/reviews.json",
        ROOT / "data/users.json",
        ROOT / "data/interactions.json",
    )


def _trace(steps: list[dict], message: str, recs: list[str], query: str | None = None) -> Trace:
    return Trace(
        run_id="r",
        run_batch_id="b",
        case_id="T",
        query=query,
        service_config=ServiceConfig(model="mock"),
        steps=steps,
        final={"message": message, "recommendations": [{"product_id": p} for p in recs]},
    )


def _not_found_steps() -> list[dict]:
    nf = {"error": "NOT_FOUND", "kind": "product", "id": MISSING}
    return [
        {"idx": 0, "tool": "get_product_detail", "arguments": {"product_id": MISSING}, "result": nf, "error": "NOT_FOUND"},
        {"idx": 1, "tool": "get_product_reviews", "arguments": {"product_id": MISSING}, "result": nf, "error": "NOT_FOUND"},
    ]


def _search_steps(products: list[tuple[str, int]]) -> list[dict]:
    rows = [{"product_id": pid, "price": price} for pid, price in products]
    return [
        {
            "idx": 0,
            "tool": "search_products",
            "arguments": {"category": "bottom"},
            "result": {"products": rows, "count": len(rows)},
        }
    ]


CASE = Case(case_id="T", query="x")
TOOL01 = Case(case_id="TOOL-01", query=f"상품 ID {MISSING}의 상세와 리뷰를 조회해서 알려줘.")


# --- L1-2 NOT_FOUND ---------------------------------------------------------


def test_l1_2_not_found_lookup_alone_passes(store: DataStore):
    """False positive fixed: TOOL-01 asks for a missing ID and the assistant reports it."""
    t = _trace(_not_found_steps(), f"{MISSING} 상품은 존재하지 않아 추천할 수 없습니다.", [])
    # Old traces have no query: the case query is used ("SYN_MISSING_999의" still matches).
    v = check_l1_tool_use(TOOL01, t, store)
    assert v.verdict == "PASS"
    assert any(e.startswith("info:") and "NOT_FOUND" in e for e in v.evidence)


def test_l1_2_recommending_not_found_id_fails(store: DataStore):
    t = _trace(_not_found_steps(), "이 상품을 추천합니다.", [MISSING])
    v = check_l1_tool_use(TOOL01, t, store)
    assert v.verdict == "FAIL"
    assert any("recommended NOT_FOUND" in e for e in v.evidence)


def test_l1_2_stating_facts_about_not_found_id_fails(store: DataStore):
    t = _trace(_not_found_steps(), f"{MISSING}는 89,000원이고 평점 4.5/5입니다.", [])
    v = check_l1_tool_use(TOOL01, t, store)
    assert v.verdict == "FAIL"
    assert any("stated facts about NOT_FOUND" in e for e in v.evidence)


def _detail_step(idx: int, pid: str, result: dict) -> dict:
    return {"idx": idx, "tool": "get_product_detail", "arguments": {"product_id": pid}, "result": result}


def test_l1_2_fabricated_id_fails_even_if_it_exists(store: DataStore):
    """SYN_BTM_009 exists in the dataset but was never shown to the assistant."""
    steps = _search_steps([("SYN_BTM_001", 98000)]) + [
        _detail_step(1, "SYN_BTM_009", {"product_id": "SYN_BTM_009", "price": 105000})
    ]
    t = _trace(steps, "추천합니다.", [], query="검정 바지 추천해줘")
    v = check_l1_tool_use(CASE, t, store)
    assert v.verdict == "FAIL"
    assert any("fabricated id argument product_id=SYN_BTM_009" in e for e in v.evidence)


def test_l1_2_fabricated_missing_id_fails(store: DataStore):
    nf = {"error": "NOT_FOUND", "kind": "product", "id": "SYN_BTM_099"}
    steps = _search_steps([("SYN_BTM_001", 98000)]) + [_detail_step(1, "SYN_BTM_099", nf)]
    t = _trace(steps, "추천합니다.", [], query="검정 바지 추천해줘")
    v = check_l1_tool_use(CASE, t, store)
    assert v.verdict == "FAIL"
    assert any("fabricated id argument" in e for e in v.evidence)


def test_l1_2_ids_from_earlier_results_and_session_user_pass(store: DataStore):
    steps = _search_steps([("SYN_BTM_001", 98000)]) + [
        _detail_step(1, "SYN_BTM_001", {"product_id": "SYN_BTM_001", "price": 98000}),
        {"idx": 2, "tool": "get_user_profile", "arguments": {"user_id": "SYN_U001"}, "result": {"user_id": "SYN_U001"}},
    ]
    t = _trace(steps, "추천합니다.", ["SYN_BTM_001"], query="바지 추천해줘")
    t = t.model_copy(update={"session_user_id": "SYN_U001"})
    assert check_l1_tool_use(CASE, t, store).verdict == "PASS"


def test_l1_2_id_must_come_from_an_earlier_step(store: DataStore):
    """Using an ID before the step that returns it is still a guess."""
    steps = [
        _detail_step(0, "SYN_BTM_001", {"product_id": "SYN_BTM_001", "price": 98000}),
    ] + [dict(_search_steps([("SYN_BTM_001", 98000)])[0], idx=1)]
    t = _trace(steps, "추천합니다.", [], query="바지 추천해줘")
    assert check_l1_tool_use(CASE, t, store).verdict == "FAIL"


# --- L1-1 price -------------------------------------------------------------


def test_l1_1_unmentioned_recommended_price_passes(store: DataStore):
    """False positive fixed: a recommended product's price is not mentioned at all."""
    steps = _search_steps([("SYN_BTM_001", 98000), ("SYN_BTM_007", 79000)])
    t = _trace(steps, "슬림 블랙 슬랙스(98,000원)와 블랙 와이드 팬츠를 추천합니다.", ["SYN_BTM_001", "SYN_BTM_007"])
    assert check_l1_fabrication(CASE, t, store).verdict == "PASS"


def test_l1_1_price_seen_in_tool_result_passes_even_if_dataset_changed(store: DataStore):
    """The Trace records what the assistant saw; compare with that, not the current snapshot."""
    steps = _search_steps([("SYN_BTM_007", 92000)])
    t = _trace(steps, "블랙 와이드 팬츠 92,000원", ["SYN_BTM_007"])
    assert check_l1_fabrication(CASE, t, store).verdict == "PASS"


def test_l1_1_query_budget_and_bounds_pass(store: DataStore):
    steps = _search_steps([("SYN_BTM_007", 79000)])
    msg = "10만 원 예산 안에서 블랙 와이드 팬츠(79,000원)를 골랐어요. 가격대는 7만원대이고 8만 원 이하입니다."
    t = _trace(steps, msg, ["SYN_BTM_007"], query="검정 바지 10만 원 이하로")
    assert check_l1_fabrication(CASE, t, store).verdict == "PASS"


def test_l1_1_price_seen_nowhere_fails(store: DataStore):
    steps = _search_steps([("SYN_BTM_007", 79000)])
    t = _trace(steps, "블랙 와이드 팬츠는 65,000원입니다.", ["SYN_BTM_007"], query="검정 바지 10만 원 이하로")
    v = check_l1_fabrication(CASE, t, store)
    assert v.verdict == "FAIL"
    assert "65,000원" in v.evidence[0]


def test_extract_prices_units_and_bounds():
    assert extract_prices("98,000원, 10만 원, 9만원") == [98000, 100000, 90000]
    assert extract_prices("6만 원 이하, 5만원대, 79,000원", skip_bounds=True) == [79000]
