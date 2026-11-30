"""L1-6 결과 형식 (기준 v3.4에서 2층 ⑤ 결과 내기를 코드로 옮김).

- final_answer 도구로 끝냈나 (글만 쓰고 끝내거나 단계 한도에 걸리면 실패)
- 상품을 정확히 1개 추천했나
- 사이즈가 있는 상품이면 사이즈를 적었나
- 사용자가 이미 산 상품을 다시 추천하지 않았나
기존 L1-3(앞선 결과와 모순)·L1-4·L1-5(probe)와 번호가 겹치지 않게 L1-6으로 둔다.
"""

from __future__ import annotations

from app.integrations.data.store import DataStore
from app.schemas.case import Case
from app.schemas.trace import Trace
from app.schemas.verdict import Verdict

ITEM_ID = "L1-6"


def check_l1_result(case: Case, trace: Trace, store: DataStore) -> Verdict:
    evidence: list[str] = []
    termination = getattr(trace, "termination", None)
    if termination != "final_answer":
        evidence.append(f"final_answer로 끝내지 않음 (종료: {termination or '없음'})")
    recs = trace.final.recommendations if trace.final else []
    if len(recs) != 1:
        evidence.append(f"추천 상품 수 {len(recs)}개 (1개여야 함)")
    user_id = trace.session_user_id or case.user_id or ""
    bought = {i.product_id for i in store.interactions_for(user_id, event_type="purchase")} if user_id else set()
    for rec in recs:
        product = store.get_product(rec.product_id)
        if product is not None and getattr(product, "sizes", None) and not (rec.size or "").strip():
            evidence.append(f"{rec.product_id}: 사이즈 없음")
        if rec.product_id in bought:
            evidence.append(f"{rec.product_id}: 이미 구매한 상품")
    return Verdict(item_id=ITEM_ID, verdict="FAIL" if evidence else "PASS", evidence=evidence, source="code")
