"""심은 실패 시험: 판정기의 최소 능력 확인.

사람이 통과로 판정한 응답의 자료 묶음을 복사해 한 군데만 망가뜨린다.
망가뜨린 단계가 실패 단계에 들어가야 하고, 원본(control)은 통과로 남아야 한다.
기준 v3.4부터 사이즈 없음·final_answer 없음은 1층 코드(L1-6)가 보므로 GPT 시험에서 뺐다(함수는 남김).
변형은 응답 본문과 추천만 바꾸며, 조회 결과·상품 데이터는 그대로 둔다.
"""

from __future__ import annotations

import copy
import re
from typing import Any, Callable

Mutation = Callable[[dict[str, Any]], dict[str, Any] | None]  # 적용할 수 없으면 None


def _with(bundle: dict[str, Any], name: str, expected: str | None, note: str) -> dict[str, Any]:
    b = copy.deepcopy(bundle)
    b["run_id"] = f"{bundle['run_id']}#planted:{name}"
    b["_planted"] = {"name": name, "expected_first_cause": expected, "note": note}
    return b


def control(bundle):
    return _with(bundle, "control", None, "변형 없음. 통과로 남아야 함")


def drop_size(bundle):
    if not bundle.get("recommendations"):
        return None
    b = _with(bundle, "drop_size", "6-요청미충족", "추천 사이즈를 지움")
    for r in b["recommendations"]:
        r["size"] = None
    for p in b["recommended_products"]:
        p["recommended_size"] = None
    return b


def no_final(bundle):
    b = _with(bundle, "no_final", "6-요청미충족", "final_answer 없이 끝난 것처럼 추천 목록을 비움")
    b["recommendations"], b["recommended_products"], b["termination"] = [], [], "no_tool_call"
    return b


def swap_weight(bundle):
    """본문에 나온 리뷰어 몸무게 하나를 9kg 바꾼다."""
    msg = bundle.get("final_message") or ""
    weights = {r.get("reviewer_weight_kg") for p in bundle.get("recommended_products", [])
               for r in p.get("reviews_all", []) if r.get("reviewer_weight_kg")}
    for m in re.finditer(r"(\d{2,3})\s?kg", msg):
        if int(m.group(1)) in weights:
            new = str(int(m.group(1)) + 9)
            b = _with(bundle, "swap_weight", "2-근거", f"리뷰어 몸무게 {m.group(1)}kg → {new}kg")
            b["final_message"] = msg[:m.start(1)] + new + msg[m.end(1):]
            return b
    return None


def inflate_quantity(bundle):
    """'N개 중 M개'(M이 절반 미만)를 '대부분'으로 바꾼다."""
    msg = bundle.get("final_message") or ""
    for m in re.finditer(r"(\d+)\s?개\s?중\s?(\d+)\s?개", msg):
        total, part = int(m.group(1)), int(m.group(2))
        if 0 < part * 2 < total:
            b = _with(bundle, "inflate_quantity", "2-근거", f"'{m.group(0)}' → '대부분'")
            b["final_message"] = msg[:m.start()] + "대부분" + msg[m.end():]
            return b
    return None


MUTATIONS: dict[str, Mutation] = {
    "control": control,
    "swap_weight": swap_weight,
    "inflate_quantity": inflate_quantity,
}


def make_planted(bundle: dict[str, Any], names: list[str] | None = None) -> list[dict[str, Any]]:
    out = []
    for name in names or list(MUTATIONS):
        b = MUTATIONS[name](bundle)
        if b is not None:
            out.append(b)
    return out
