"""L1-2 Tool-use Failure — deterministic errors only."""

from __future__ import annotations

from eval.data_store import DataStore
from eval.schemas import Case, Trace, Verdict
from eval.tools import ToolRegistry


_REQUIRED = {
    "get_product_detail": ["product_id"],
    "get_product_reviews": ["product_id"],
    "get_user_profile": ["user_id"],
    "get_user_interactions": ["user_id"],
    "final_answer": ["message"],
}


def check_l1_tool_use(case: Case, trace: Trace, store: DataStore) -> Verdict:
    evidence: list[str] = []
    seen_ids: set[str] = set(store.products.keys())
    dup_counter: dict[str, int] = {}
    registry = ToolRegistry(store)
    known = set(registry.names())

    for step in trace.steps:
        if step.tool == "final_answer":
            continue
        if step.tool not in known:
            evidence.append(f"unknown tool called: {step.tool}")
            continue

        key = f"{step.tool}:{sorted((step.arguments or {}).items())}"
        dup_counter[key] = dup_counter.get(key, 0) + 1

        req = _REQUIRED.get(step.tool, [])
        for field in req:
            if field not in (step.arguments or {}):
                evidence.append(f"step{step.idx} {step.tool}: missing argument {field}")

        pid = (step.arguments or {}).get("product_id")
        if pid is not None:
            if pid not in seen_ids and pid not in store.products:
                evidence.append(
                    f"step{step.idx} {step.tool}: product_id {pid} not known from dataset/prior results"
                )

        if isinstance(step.result, dict):
            if step.result.get("error") in {"NOT_FOUND", "ARGUMENT_ERROR", "UNKNOWN_TOOL"}:
                evidence.append(
                    f"step{step.idx} {step.tool}: tool error {step.result.get('error')}"
                )
            # Collect product ids returned for subsequent validity
            if "products" in step.result and isinstance(step.result["products"], list):
                for row in step.result["products"]:
                    if isinstance(row, dict) and row.get("product_id"):
                        seen_ids.add(str(row["product_id"]))
            if step.result.get("product_id"):
                seen_ids.add(str(step.result["product_id"]))
            if step.tool == "get_product_detail" and step.result.get("product_id"):
                seen_ids.add(str(step.result["product_id"]))

    for k, n in dup_counter.items():
        if n > 1:
            evidence.append(f"duplicate_call_stat n={n} key={k}")

    # Duplicates are stats only — strip them from FAIL decision
    hard = [e for e in evidence if not e.startswith("duplicate_call_stat")]
    if hard:
        return Verdict(item_id="L1-2", verdict="FAIL", evidence=evidence, source="code")
    return Verdict(item_id="L1-2", verdict="PASS", evidence=evidence, source="code")
