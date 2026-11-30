"""L1-3 State-dependency Error."""

from __future__ import annotations

from app.integrations.data.store import DataStore
from app.schemas.case import Case
from app.schemas.trace import Trace
from app.schemas.verdict import Verdict


def check_l1_state(case: Case, trace: Trace, store: DataStore) -> Verdict:
    evidence: list[str] = []
    known_product_ids: set[str] = set()
    empty_search_happened = False

    for step in trace.steps:
        if step.tool == "search_products" and isinstance(step.result, dict):
            products = step.result.get("products") or []
            if not products:
                empty_search_happened = True
            for row in products:
                if isinstance(row, dict) and row.get("product_id"):
                    known_product_ids.add(str(row["product_id"]))

        if step.tool == "get_product_detail" and isinstance(step.result, dict):
            if step.result.get("product_id") and not step.result.get("error"):
                known_product_ids.add(str(step.result["product_id"]))

        pid = (step.arguments or {}).get("product_id")
        if pid and step.tool in {
            "get_product_detail",
            "get_product_reviews",
        }:
            # Calling with ID never seen and not in catalog is already L1-2;
            # here: after empty search, inventing an unseen ID is state error.
            if empty_search_happened and pid not in known_product_ids and pid not in store.products:
                evidence.append(
                    f"step{step.idx}: used product_id {pid} after empty/unknown search results"
                )

    # Stock-related rules from spec reference get_product_stock — not in V1 dataset.
    # Skip stock checks.

    if evidence:
        return Verdict(item_id="L1-3", verdict="FAIL", evidence=evidence, source="code")
    return Verdict(item_id="L1-3", verdict="PASS", evidence=[], source="code")
