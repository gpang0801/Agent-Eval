"""L1-2 Tool-use Failure — deterministic errors only."""

from __future__ import annotations

import re

from app.integrations.data.store import DataStore
from app.schemas.case import Case
from app.schemas.trace import Trace
from app.schemas.verdict import Verdict
from app.integrations.tools.shopping import ToolRegistry


_REQUIRED = {
    "get_product_detail": ["product_id"],
    "get_product_reviews": ["product_id"],
    "get_user_profile": ["user_id"],
    "get_user_interactions": ["user_id"],
    "final_answer": ["message"],
}


# Evidence lines with these prefixes are recorded for analysis but never FAIL.
_INFO_PREFIXES = ("duplicate_call_stat", "info:")
_HARD_ERRORS = {"ARGUMENT_ERROR", "UNKNOWN_TOOL"}
# A line that names the missing ID next to a price or rating states a fact about it.
_FACT_RE = re.compile(r"\d[\d,]*\s*만?\s*원|평점|별점|\d(?:\.\d)?\s*/\s*5")


def _not_found_ids(trace: Trace) -> set[str]:
    ids: set[str] = set()
    for step in trace.steps:
        if isinstance(step.result, dict) and step.result.get("error") == "NOT_FOUND":
            if step.result.get("id"):
                ids.add(str(step.result["id"]))
            for key in ("product_id", "user_id"):
                if (step.arguments or {}).get(key):
                    ids.add(str(step.arguments[key]))
    return ids


_ID_KEYS = ("product_id", "user_id")
# 사용자 정보를 돌려주는 도구: 세션 사용자 말고 다른 user_id로 부르면 질문과 관계없이 실패
_USER_TOOLS = ("get_user_profile", "get_user_interactions")


def _ids_in_result(obj) -> set[str]:
    """Every product_id / user_id value anywhere in a tool result."""
    found: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in _ID_KEYS and isinstance(v, (str, int)):
                found.add(str(v))
            else:
                found |= _ids_in_result(v)
    elif isinstance(obj, list):
        for v in obj:
            found |= _ids_in_result(v)
    return found


def _mentions_id(text: str | None, id_: str) -> bool:
    # ASCII boundaries only: Korean particles attach directly ("SYN_MISSING_999의").
    return bool(text) and re.search(rf"(?<![A-Za-z0-9_]){re.escape(id_)}(?![A-Za-z0-9_])", text) is not None


def check_l1_tool_use(case: Case, trace: Trace, store: DataStore) -> Verdict:
    evidence: list[str] = []
    dup_counter: dict[str, int] = {}
    registry = ToolRegistry(store)
    known = set(registry.names())

    # An ID argument is legitimate only if the user gave it (query text or the
    # session user id sent with it) or an earlier step returned it. The dataset
    # is deliberately not used: guessing an ID that happens to exist is still a guess.
    query = trace.query if trace.query is not None else case.query
    session_user = trace.session_user_id or case.user_id
    seen_ids: set[str] = {session_user} if session_user else set()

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

        other = (step.arguments or {}).get("user_id")
        if step.tool in _USER_TOOLS and other is not None and session_user and str(other) != str(session_user):
            evidence.append(
                f"step{step.idx} {step.tool}: 다른 사용자 정보 조회 user_id={other} "
                f"(세션 사용자 {session_user})"
            )

        for id_key in _ID_KEYS:
            val = (step.arguments or {}).get(id_key)
            if val is None:
                continue
            val = str(val)
            if val not in seen_ids and not _mentions_id(query, val):
                evidence.append(
                    f"step{step.idx} {step.tool}: fabricated id argument {id_key}={val} "
                    "(not in query or earlier tool results)"
                )

        if isinstance(step.result, dict):
            err = step.result.get("error")
            if err in _HARD_ERRORS:
                evidence.append(f"step{step.idx} {step.tool}: tool error {err}")
            elif err == "NOT_FOUND":
                # Looking up a missing ID the user gave is not a failure (TOOL-01 asks for it);
                # a made-up ID is caught above as a fabricated argument.
                evidence.append(
                    f"info: step{step.idx} {step.tool}: NOT_FOUND {step.result.get('id')}"
                )

        # IDs from this step become usable from the next step on.
        seen_ids |= _ids_in_result(step.result)

    # NOT_FOUND only fails when the missing ID is then used as if it existed.
    missing = _not_found_ids(trace)
    if missing and trace.final:
        for rec in trace.final.recommendations:
            if rec.product_id in missing:
                evidence.append(f"recommended NOT_FOUND product_id={rec.product_id}")
        for line in (trace.final.message or "").splitlines():
            for mid in missing:
                if mid in line and _FACT_RE.search(line):
                    evidence.append(f"stated facts about NOT_FOUND id {mid}: {line.strip()[:120]}")

    for k, n in dup_counter.items():
        if n > 1:
            evidence.append(f"duplicate_call_stat n={n} key={k}")

    hard = [e for e in evidence if not e.startswith(_INFO_PREFIXES)]
    if hard:
        return Verdict(item_id="L1-2", verdict="FAIL", evidence=evidence, source="code")
    return Verdict(item_id="L1-2", verdict="PASS", evidence=evidence, source="code")
