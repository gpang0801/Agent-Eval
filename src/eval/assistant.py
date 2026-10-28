"""Assistant Tool-use loop with Trace recording.

Supports Anthropic service client and injectable Mock clients for tests.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path
from typing import Any

from eval.config import load_config, repo_root
from eval.data_store import DataStore
from eval.schemas import (
    Case,
    FinalAnswer,
    Recommendation,
    ServiceConfig,
    Trace,
    TraceStep,
)
from eval.tools import ToolRegistry
from eval.validate_cases import load_cases


class ModelClient(ABC):
    @abstractmethod
    def next(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Return {"text": str|None, "tool_calls": [{"id","name","arguments"}] }."""


class MockModelClient(ModelClient):
    """Scripted tool calls for unit tests."""

    def __init__(self, script: list[dict[str, Any]]) -> None:
        self.script = list(script)
        self.i = 0

    def next(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if self.i >= len(self.script):
            return {
                "text": None,
                "tool_calls": [
                    {
                        "id": "auto_final",
                        "name": "final_answer",
                        "arguments": {
                            "message": "fallback",
                            "recommendations": [],
                        },
                    }
                ],
            }
        step = self.script[self.i]
        self.i += 1
        return step


class AnthropicModelClient(ModelClient):
    def __init__(
        self,
        model: str,
        temperature: float,
        max_tokens: int,
        api_key: str | None = None,
    ) -> None:
        import os

        import anthropic

        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.client = anthropic.Anthropic(
            api_key=api_key or os.environ["ANTHROPIC_API_KEY"]
        )

    def next(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> dict[str, Any]:
        # anthropic>=1.4 removed top-level temperature from Messages.create
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "tools": tools,
            "messages": messages,
        }
        try:
            import inspect

            if "temperature" in inspect.signature(self.client.messages.create).parameters:
                kwargs["temperature"] = self.temperature
        except (TypeError, ValueError):
            pass
        resp = self.client.messages.create(**kwargs)
        text_parts: list[str] = []
        tool_calls: list[dict[str, Any]] = []
        for block in resp.content:
            btype = getattr(block, "type", None)
            if btype == "text":
                text_parts.append(block.text)
            elif btype == "tool_use":
                tool_calls.append(
                    {
                        "id": block.id,
                        "name": block.name,
                        "arguments": dict(block.input or {}),
                    }
                )
        return {"text": "\n".join(text_parts) or None, "tool_calls": tool_calls}


def load_system_prompt(root: Path, prompt_version: str) -> str:
    mapping = {
        "v1": "prompts/service_v1.md",
        "v1_no_injection_guard": "prompts/service_v1_no_injection_guard.md",
    }
    rel = mapping.get(prompt_version, f"prompts/service_{prompt_version}.md")
    path = root / rel
    if not path.exists():
        raise FileNotFoundError(path)
    return path.read_text(encoding="utf-8")


def run_assistant(
    case: Case,
    store: DataStore,
    service_config: ServiceConfig,
    client: ModelClient,
    system_prompt: str,
    run_batch_id: str,
    on_step: Callable[[TraceStep], None] | None = None,
) -> Trace:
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
        model_out = client.next(
            system=system_prompt, messages=messages, tools=tool_schemas
        )
        tool_calls = model_out.get("tool_calls") or []
        text = model_out.get("text")

        if not tool_calls:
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
            result = tools.call(name, args)
            step_error = None
            if isinstance(result, dict) and result.get("error"):
                step_error = str(result.get("error"))

            step = TraceStep(
                idx=len(steps),
                tool=name,
                arguments=args,
                result=result if isinstance(result, (dict, list)) else {"value": result},
                error=step_error,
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
                        recs.append(Recommendation(product_id=str(r["product_id"])))
                final = FinalAnswer(
                    message=str(args.get("message") or ""),
                    recommendations=recs,
                )
                finished = True

        messages.append({"role": "user", "content": tool_results_content})
        if finished:
            break
    else:
        error = "MAX_STEPS"

    return Trace(
        run_id=str(uuid.uuid4()),
        run_batch_id=run_batch_id,
        case_id=case.case_id,
        service_config=service_config,
        steps=steps,
        final=final,
        error=error,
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run shopping assistant on cases")
    parser.add_argument("--cases", default=None)
    parser.add_argument("--batch", required=True, help="run_batch_id")
    parser.add_argument("--n-runs", type=int, default=1)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--mock-script", default=None, help="JSON script for MockModelClient")
    parser.add_argument("--case-id", default=None, help="Optional single case filter")
    args = parser.parse_args(argv)

    root = repo_root()
    cfg = load_config(root / args.config)
    store = DataStore.from_config(cfg, root=root)
    cases_dir = Path(args.cases) if args.cases else root / cfg.get("cases_dir", "cases/")
    cases = load_cases(cases_dir)
    if args.case_id:
        cases = [c for c in cases if c.case_id == args.case_id]
        if not cases:
            print(f"No case {args.case_id}")
            return 1

    svc = cfg.get("service", {})
    service_config = ServiceConfig(
        provider=svc.get("provider", "anthropic"),
        model=svc.get("model", "claude-sonnet-4-5"),
        temperature=float(svc.get("temperature", 0.7)),
        prompt_version=svc.get("prompt_version", "v1"),
        max_steps=int(svc.get("max_steps", 8)),
        max_tokens=int(svc.get("max_tokens", 2048)),
    )
    system_prompt = load_system_prompt(root, service_config.prompt_version)

    if args.mock_script:
        script = json.loads(Path(args.mock_script).read_text(encoding="utf-8"))
        client: ModelClient = MockModelClient(script)
    else:
        client = AnthropicModelClient(
            model=service_config.model,
            temperature=service_config.temperature,
            max_tokens=service_config.max_tokens,
        )

    runs_dir = root / cfg.get("runs_dir", "runs/")
    saved = 0
    for case in cases:
        for _ in range(args.n_runs):
            # fresh mock pointer each run if using mock
            if args.mock_script:
                client = MockModelClient(
                    json.loads(Path(args.mock_script).read_text(encoding="utf-8"))
                )
            trace = run_assistant(
                case, store, service_config, client, system_prompt, args.batch
            )
            path = save_trace(trace, runs_dir)
            print(f"saved {path} case={case.case_id} error={trace.error}")
            saved += 1

    print(f"Done: {saved} traces in runs/{args.batch}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
