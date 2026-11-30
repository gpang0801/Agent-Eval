"""Shared config helpers."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml


_ENV_PATTERN = re.compile(r"\$\{([^}:]+)(?::([^}]*))?\}")


def _expand_env(value: str) -> str:
    def repl(m: re.Match[str]) -> str:
        key, default = m.group(1), m.group(2)
        return os.environ.get(key, default if default is not None else "")

    return _ENV_PATTERN.sub(repl, value)


def _walk_expand(obj: Any) -> Any:
    if isinstance(obj, str):
        return _expand_env(obj)
    if isinstance(obj, list):
        return [_walk_expand(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _walk_expand(v) for k, v in obj.items()}
    return obj


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    root = Path.cwd()
    cfg_path = Path(path) if path else root / "config.yaml"
    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    return _walk_expand(raw or {})


def repo_root() -> Path:
    return Path.cwd()
