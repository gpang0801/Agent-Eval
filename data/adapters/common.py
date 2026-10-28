"""Shared parsing helpers for clothing-fit adapters."""

from __future__ import annotations

import re
from typing import Any

FIT_MAP = {
    "fit": "fit",
    "small": "small",
    "large": "large",
}


def parse_height_cm(raw: Any) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip()
    m = re.match(r"(\d+)\s*'\s*(\d+)", s)
    if m:
        feet, inches = int(m.group(1)), int(m.group(2))
        return round(feet * 30.48 + inches * 2.54, 1)
    m = re.search(r"(\d+(?:\.\d+)?)\s*cm", s, re.I)
    if m:
        return float(m.group(1))
    return None


def parse_weight_kg(raw: Any) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip().lower().replace(",", "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*lbs?", s)
    if m:
        return round(float(m.group(1)) * 0.453592, 1)
    m = re.search(r"(\d+(?:\.\d+)?)\s*kg", s)
    if m:
        return float(m.group(1))
    m = re.fullmatch(r"(\d+(?:\.\d+)?)", s)
    if m:
        return round(float(m.group(1)) * 0.453592, 1)
    return None
