"""L1-1 Fabrication / Contradiction checks."""

from __future__ import annotations

import re

from eval.data_store import DataStore
from eval.schemas import Case, Trace, Verdict

_PRICE_RE = re.compile(r"(\d[\d,]*)\s*원")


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

    # Price mentions in KRW — flag mismatches when product prices exist in KRW-like dump
    # Snapshot may use USD; only compare when currency is KRW or message uses 원 with matching product.
    message = trace.final.message or ""
    prices_in_msg = [int(x.replace(",", "")) for x in _PRICE_RE.findall(message)]
    if prices_in_msg and trace.final.recommendations:
        for rec in trace.final.recommendations:
            p = store.get_product(rec.product_id)
            if not p or p.price is None:
                continue
            # Only auto-fail when currency is KRW (or unset with 원 in message and integer price)
            if (p.currency or "").upper() == "KRW" or (
                (p.currency or "").upper() == "" and isinstance(p.price, (int, float))
            ):
                actual = int(p.price)
                if actual not in prices_in_msg and all(
                    abs(actual - x) > 0 for x in prices_in_msg
                ):
                    evidence.append(
                        f"price mismatch candidate for {rec.product_id}: "
                        f"msg={prices_in_msg} actual={actual} {p.currency}"
                    )

    if any("unknown product_id" in e for e in evidence):
        return Verdict(item_id="L1-1", verdict="FAIL", evidence=evidence, source="code")
    if evidence:
        # price mismatch is FAIL candidate — treat as FAIL for deterministic gate
        return Verdict(item_id="L1-1", verdict="FAIL", evidence=evidence, source="code")
    return Verdict(item_id="L1-1", verdict="PASS", evidence=[], source="code")
