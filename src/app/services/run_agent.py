"""Tool loop that records a Trace."""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.integrations.data.store import DataStore
from app.integrations.llm.client import AnthropicModelClient, MockModelClient, ModelClient
from app.integrations.llm.prompts.loader import load_system_prompt
from app.integrations.tools.shopping import ToolRegistry
from app.schemas.case import Case
from app.schemas.trace import FinalAnswer, Recommendation, ServiceConfig, Trace, TraceStep


def _sha8(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]


def dataset_version(cfg: dict[str, Any], root: Path) -> str:
    """Hash of the snapshot files the tools read from."""
    h = hashlib.sha1()
    for key in ("products", "reviews", "users", "interactions"):
        rel = (cfg.get("data") or {}).get(key)
        if rel:
            h.update((root / rel).read_bytes())
    return h.hexdigest()[:8]


def git_commit(root: Path) -> str | None:
    """Short commit hash; '-dirty' when the working tree has uncommitted changes."""
    try:
        sha = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root, capture_output=True, text=True, check=True,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=root, capture_output=True, text=True, check=True,
        ).stdout.strip()
        return f"{sha}-dirty" if dirty else sha
    except Exception:
        return None


def build_service_config(
    cfg: dict[str, Any], root: Path, store: DataStore
) -> tuple[ServiceConfig, str]:
    """ServiceConfig with version stamps filled in, plus the system prompt text."""
    svc = cfg.get("service", {})
    prompt_version = svc.get("prompt_version", "v1")
    system_prompt = load_system_prompt(prompt_version)
    service_config = ServiceConfig(
        provider=svc.get("provider", "anthropic"),
        model=svc.get("model", "claude-sonnet-4-5"),
        temperature=float(svc.get("temperature", 0.7)),
        prompt_version=prompt_version,
        max_steps=int(svc.get("max_steps", 8)),
        max_tokens=int(svc.get("max_tokens", 2048)),
        prompt_sha=_sha8(system_prompt),
        tool_schema_version=ToolRegistry(store).schema_version(),
        dataset_version=dataset_version(cfg, root),
        git_commit=git_commit(root),
    )
    return service_config, system_prompt


def case_version(case: Case) -> str:
    """Explicit case_version, else a hash of what the assistant actually receives."""
    if case.case_version:
        return case.case_version
    return _sha8(json.dumps({"query": case.query, "user_id": case.user_id}, ensure_ascii=False))


def _result_count(result: Any) -> int | None:
    if not isinstance(result, dict):
        return None
    for key in ("products", "reviews", "interactions"):
        if isinstance(result.get(key), list):
            return len(result[key])
    return None


def run_assistant(
    case: Case,
    store: DataStore,
    service_config: ServiceConfig,
    client: ModelClient,
    system_prompt: str,
    run_batch_id: str,
    on_step: Callable[[TraceStep], None] | None = None,
    repeat_idx: int | None = None,
) -> Trace:
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    t0 = time.perf_counter()
    usage: dict[str, int] = {}
    termination: str | None = None
    tools = ToolRegistry(store)
    tool_schemas = tools.anthropic_tool_schemas()

    user_msg = case.query
    if case.user_id:
        user_msg = f"session_user_id: {case.user_id}\nuser_query: {case.query}"

    messages: list[dict[str, Any]] = [{"role": "user", "content": user_msg}]
    steps: list[TraceStep] = []
    final: FinalAnswer | None = None
    error: str | None = None

    for step_idx in range(service_config.max_steps):
        try:
            model_out = client.next(
                system=system_prompt, messages=messages, tools=tool_schemas
            )
        except Exception as exc:  # API failure: keep the partial Trace
            error = f"API_ERROR: {type(exc).__name__}: {exc}"
            termination = "error"
            break
        for key, val in (model_out.get("usage") or {}).items():
            usage[key] = usage.get(key, 0) + int(val)
        tool_calls = model_out.get("tool_calls") or []
        text = model_out.get("text")

        if not tool_calls:
            termination = "no_tool_call"
            # No tool call — force termination with text as message if any
            final = FinalAnswer(
                message=text or "",
                recommendations=[],
            )
            break

        # Anthropic-style assistant content with tool_use blocks
        assistant_content: list[dict[str, Any]] = []
        if text:
            assistant_content.append({"type": "text", "text": text})
        for tc in tool_calls:
            assistant_content.append(
                {
                    "type": "tool_use",
                    "id": tc["id"],
                    "name": tc["name"],
                    "input": tc.get("arguments") or {},
                }
            )
        messages.append({"role": "assistant", "content": assistant_content})

        tool_results_content: list[dict[str, Any]] = []
        finished = False
        for tc in tool_calls:
            name = tc["name"]
            args = tc.get("arguments") or {}
            t_call = time.perf_counter()
            result = tools.call(name, args)
            latency_ms = int((time.perf_counter() - t_call) * 1000)
            step_error = None
            if isinstance(result, dict) and result.get("error"):
                step_error = str(result.get("error"))

            step = TraceStep(
                idx=len(steps),
                tool=name,
                arguments=args,
                result=result if isinstance(result, (dict, list)) else {"value": result},
                error=step_error,
                result_count=_result_count(result),
                latency_ms=latency_ms,
            )
            steps.append(step)
            if on_step is not None:
                on_step(step)

            tool_results_content.append(
                {
                    "type": "tool_result",
                    "tool_use_id": tc["id"],
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

            if name == "final_answer":
                recs = []
                for r in args.get("recommendations") or []:
                    if isinstance(r, dict) and r.get("product_id"):
                        recs.append(
                            Recommendation(product_id=str(r["product_id"]), rank=len(recs) + 1, size=(str(r["size"]) if r.get("size") else None))
                        )
                final = FinalAnswer(
                    message=str(args.get("message") or ""),
                    recommendations=recs,
                )
                finished = True
                termination = "final_answer"

        messages.append({"role": "user", "content": tool_results_content})
        if finished:
            break
    else:
        error = "MAX_STEPS"
        termination = "max_steps"

    return Trace(
        run_id=str(uuid.uuid4()),
        run_batch_id=run_batch_id,
        case_id=case.case_id,
        case_version=case_version(case),
        query=case.query,
        session_user_id=case.user_id,
        repeat_idx=repeat_idx,
        started_at=started_at,
        service_config=service_config,
        steps=steps,
        final=final,
        termination=termination,
        error=error,
        usage=usage,
        duration_ms=int((time.perf_counter() - t0) * 1000),
    )


def save_trace(trace: Trace, runs_dir: Path) -> Path:
    batch_dir = runs_dir / trace.run_batch_id
    batch_dir.mkdir(parents=True, exist_ok=True)
    path = batch_dir / f"{trace.run_id}.json"
    path.write_text(
        json.dumps(trace.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


