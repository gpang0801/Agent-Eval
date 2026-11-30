"""Load the shopping assistant system prompt for a prompt version."""

from __future__ import annotations

from pathlib import Path


PROMPT_DIR = Path(__file__).parent


def load_system_prompt(version: str = "v3") -> str:
    path = PROMPT_DIR / f"system_{version}.md"
    if not path.exists():
        raise FileNotFoundError(path)
    return path.read_text(encoding="utf-8")
