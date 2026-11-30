"""L1-1 Fabrication / Contradiction checks.

가격 외에 근거 숫자도 조회 결과와 대조한다 (기준 v3.4: 숫자를 옮긴 값은 코드가 먼저 본다).
- 확실한 불일치만 FAIL: 키·몸무게 쌍이 조회한 어느 리뷰어·사용자와도 맞지 않는데 그 키나 몸무게가
  다른 사람의 값으로는 있음(값을 섞음) · "<부위> N cm"의 N이 조회한 그 부위 실측 어디에도 없음.
- 조회 결과에서 찾지 못했지만 계산했거나 범위로 말했을 수 있는 값은 실패로 두지 않고
  "확인 필요:"로 남긴다 (사람이 2층 ② 전달에서 봄).
"""

from __future__ import annotations

import re

from app.integrations.data.store import DataStore
from app.schemas.case import Case
from app.schemas.trace import Trace
from app.schemas.verdict import Verdict

# "98,000원", "98000 원", "10만 원" -> KRW integer
_PRICE_RE = re.compile(r"(\d[\d,]*)\s*(만)?\s*원")
# "6만 원 이하", "5만원대", "8만 원 아래": a budget line or price band, not a product price.
_BOUND_RE = re.compile(r"\s*(?:대|이하|아래|이내|미만|초과|이상|까지)")


def extract_prices(text: str, skip_bounds: bool = False) -> list[int]:
    out = []
    for m in _PRICE_RE.finditer(text or ""):
        if skip_bounds and _BOUND_RE.match(text, m.end()):
            continue
        value = int(m.group(1).replace(",", ""))
        out.append(value * 10000 if m.group(2) else value)
    return out


def tool_result_prices(trace: Trace) -> set[int]:
    """Prices of every product the assistant actually saw in a tool result."""
    prices: set[int] = set()
    for step in trace.steps:
        result = step.result
        if not isinstance(result, dict):
            continue
        rows = result.get("products") if isinstance(result.get("products"), list) else [result]
        for row in rows:
            if isinstance(row, dict) and row.get("product_id") and isinstance(
                row.get("price"), (int, float)
            ):
                prices.add(int(row["price"]))
    return prices


_NUM = r"(\d+(?:\.\d+)?)"
# 168cm·61kg, 168cm/61kg, 키 168cm 몸무게 61kg
_PAIR_RE = re.compile(_NUM + r"\s*cm\s*(?:[,·/\s]|에|이고|,\s*)\s*(?:(?:몸무게|체중)\s*)?" + _NUM + r"\s*kg")
_RANGE_RE = re.compile(_NUM + r"\s*(?:~|-|–)\s*" + _NUM + r"\s*(cm|kg)")
_UNIT_RE = re.compile(_NUM + r"\s*(cm|kg)")
_MEASURE_NAMES = ("총장", "가슴단면", "어깨너비", "소매길이", "허리단면", "엉덩이단면", "허벅지단면", "밑위", "밑단단면")
_MEASURE_RE = re.compile(r"(" + "|".join(_MEASURE_NAMES) + r")\s*(?:은|는|이|가|:)?\s*(?:약\s*)?" + _NUM + r"\s*cm")
# "2cm 더", "3cm 차이", "1.5cm 넉넉" 처럼 차이를 말한 값은 실측값이 아니다.
_DIFF_AFTER = re.compile(r"\s*(?:정도\s*)?(?:더|차이|크|작|넉넉|여유|짧|길|좁|넓|늘|줄|씩)")
_STR_NUM = re.compile(r"\d+(?:\.\d+)?")


def _num(text: str) -> float:
    return round(float(text), 1)


class ToolFacts:
    """에이전트가 도구 결과로 본 숫자들."""

    def __init__(self, trace: Trace, query: str):
        self.numbers: set[float] = {_num(x) for x in _STR_NUM.findall(query or "")}
        self.pairs: set[tuple[float, float]] = set()
        self.heights: set[float] = set()
        self.weights: set[float] = set()
        self.measures: dict[str, set[float]] = {}
        for step in trace.steps:
            if step.tool != "final_answer":
                self._walk(step.result)
        # 질문에 적힌 체형(선물 받을 사람 등)도 본 값으로 친다
        self.query_numbers = {_num(x) for x in _STR_NUM.findall(query or "")}

    def _walk(self, value) -> None:
        if isinstance(value, dict):
            h, w = value.get("height_cm"), value.get("weight_kg")
            if isinstance(h, (int, float)) and isinstance(w, (int, float)):
                self.pairs.add((_num(h), _num(w)))
                self.heights.add(_num(h))
                self.weights.add(_num(w))
            for key, v in value.items():
                if key in _MEASURE_NAMES and isinstance(v, (int, float)):
                    self.measures.setdefault(key, set()).add(_num(v))
                self._walk(v)
        elif isinstance(value, list):
            for v in value:
                self._walk(v)
        elif isinstance(value, bool):
            return
        elif isinstance(value, (int, float)):
            self.numbers.add(_num(value))
        elif isinstance(value, str):
            self.numbers.update(_num(x) for x in _STR_NUM.findall(value))


def check_numbers(message: str, facts: ToolFacts) -> tuple[list[str], list[str]]:
    """(실패 근거, 확인 필요) — 응답의 cm·kg 값을 조회 결과와 대조한다."""
    fails: list[str] = []
    unsure: list[str] = []
    used: list[tuple[int, int]] = []

    def taken(m) -> bool:
        return any(a <= m.start() < b for a, b in used)

    for m in _PAIR_RE.finditer(message):
        used.append(m.span())
        h, w = _num(m.group(1)), _num(m.group(2))
        if (h, w) in facts.pairs or {h, w} <= facts.query_numbers:
            continue
        if h in facts.heights or w in facts.weights:
            fails.append(f"체형 {m.group(0)}: 조회한 리뷰어·사용자 중 이 키·몸무게 쌍이 없음 (다른 사람의 값과 섞임)")
        else:
            unsure.append(f"체형 {m.group(0)}: 조회 결과에서 찾지 못함")
    for m in _RANGE_RE.finditer(message):
        if taken(m):
            continue
        used.append(m.span())
        a, b = _num(m.group(1)), _num(m.group(2))
        if a not in facts.numbers or b not in facts.numbers:
            unsure.append(f"범위 {m.group(0)}: 끝값이 조회 결과에 없음 (계산한 범위일 수 있음)")
    for m in _MEASURE_RE.finditer(message):
        if taken(m) or _DIFF_AFTER.match(message, m.end()):
            continue
        used.append(m.span())
        name, v = m.group(1), _num(m.group(2))
        if v in facts.measures.get(name, set()):
            continue
        if facts.measures.get(name):
            fails.append(f"{m.group(0)}: 조회한 {name} 실측({', '.join(str(x) for x in sorted(facts.measures[name]))}) 중에 없음")
        else:
            unsure.append(f"{m.group(0)}: 에이전트가 {name} 실측을 조회하지 않음")
    for m in _UNIT_RE.finditer(message):
        if taken(m) or _DIFF_AFTER.match(message, m.end()):
            continue
        if _num(m.group(1)) not in facts.numbers:
            unsure.append(f"{m.group(0)}: 조회 결과에서 찾지 못함")
    return fails, unsure


def check_l1_fabrication(case: Case, trace: Trace, store: DataStore) -> Verdict:
    evidence: list[str] = []
    if not trace.final:
        return Verdict(
            item_id="L1-1",
            verdict="FAIL",
            evidence=["final answer missing"],
            source="code",
        )

    for rec in trace.final.recommendations:
        if rec.product_id not in store.products:
            evidence.append(f"recommended unknown product_id={rec.product_id}")

    # A KRW amount in the message must be a price the assistant saw in a tool
    # result, or the budget from the query. Bounds/bands ("6만 원 이하") are skipped. Which product a price is attached
    # to is not checked here (that needs sentence parsing; left to L2).
    query = trace.query if trace.query is not None else case.query
    budget = set(extract_prices(query))
    allowed = tool_result_prices(trace) | budget
    for price in extract_prices(trace.final.message or "", skip_bounds=True):
        if price not in allowed:
            evidence.append(
                f"price {price:,}원 in message matches no tool-result price or query budget"
            )

    fails, unsure = check_numbers(trace.final.message or "", ToolFacts(trace, query or ""))
    evidence.extend(dict.fromkeys(fails))
    notes = list(dict.fromkeys(f"확인 필요: {x}" for x in unsure))

    if evidence:
        return Verdict(item_id="L1-1", verdict="FAIL", evidence=evidence + notes, source="code")
    return Verdict(item_id="L1-1", verdict="PASS", evidence=notes, source="code")
