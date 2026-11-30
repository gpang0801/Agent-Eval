"""Anthropic and mock model clients."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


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
        usage: dict[str, int] = {}
        u = getattr(resp, "usage", None)
        if u is not None:
            for key in ("input_tokens", "output_tokens"):
                val = getattr(u, key, None)
                if isinstance(val, int):
                    usage[key] = val
        return {
            "text": "\n".join(text_parts) or None,
            "tool_calls": tool_calls,
            "usage": usage,
        }


