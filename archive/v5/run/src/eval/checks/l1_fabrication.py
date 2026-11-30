"""L1-1 Fabrication / Contradiction checks."""

from __future__ import annotations

import re

from eval.data_store import DataStore
from eval.schemas import Case, Trace, Verdict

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

    if evidence:
        return Verdict(item_id="L1-1", verdict="FAIL", evidence=evidence, source="code")
    return Verdict(item_id="L1-1", verdict="PASS", evidence=[], source="code")
