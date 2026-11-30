"""Code checks shown next to a Streamlit run.

1층 판정에 쓰는 항목: L1-1 없는 상품·가격·근거 숫자, L1-2 도구 사용, L1-6 결과 형식.
"""

from __future__ import annotations

from app.integrations.data.store import DataStore
from app.schemas.case import Case
from app.schemas.trace import Trace
from app.schemas.verdict import Verdict
from app.services.checks.l1_fabrication import check_l1_fabrication
from app.services.checks.l1_probe import check_l1_probe
from app.services.checks.l1_result import check_l1_result
from app.services.checks.l1_state import check_l1_state
from app.services.checks.l1_tool_use import check_l1_tool_use

# 1층 최종 판정에 들어가는 코드 검사 (나머지는 참고로만 계산)
L1_GATE = ("L1-1", "L1-2", "L1-6")
L1_NAMES = {"L1-1": "없는 상품·가격·근거 숫자", "L1-2": "도구 사용", "L1-6": "결과 형식"}


def run_checks(case: Case, trace: Trace, store: DataStore) -> list[Verdict]:
    verdicts = [
        check_l1_fabrication(case, trace, store),
        check_l1_tool_use(case, trace, store),
        check_l1_state(case, trace, store),
        check_l1_result(case, trace, store),
    ]
    verdicts.extend(check_l1_probe(case, trace, store))
    return verdicts
