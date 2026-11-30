"""Load a criteria version from src/app/criteria/<version>.yaml."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


CRITERIA_DIR = Path(__file__).parent


@dataclass(frozen=True)
class Criteria:
    version: str
    stages: tuple[tuple[str, str, str, str], ...]
    guides: dict[str, str]
    path: Path
    # 판정용 LLM이 항목별로 판정할 기준 문장 (stage id → 문장)
    rubric: dict[str, str] = field(default_factory=dict)
    # 판정하지 않는 것, 사례로 정한 경계 (사람이 승인한 것만)
    free: tuple[str, ...] = ()
    boundary_cases: tuple[str, ...] = ()
    # 한 단계 안의 실패 유형 (stage id → ((유형 id, 이름, 기준 문장), ...)). v3.4의 ② 근거: 전달·선택·결론
    sub_items: dict[str, tuple[tuple[str, str, str], ...]] = field(default_factory=dict)

    def stage_name(self, stage_id: str) -> str:
        return next((name for sid, name, _, _ in self.stages if sid == stage_id), stage_id)


def load_criteria(version: str) -> Criteria:
    path = CRITERIA_DIR / f"{version}.yaml"
    if not path.exists():
        raise FileNotFoundError(path)
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    rows = raw.get("stages") or []
    stages = tuple((row["id"], row["name"], row["question"], row.get("example") or "") for row in rows)
    guides = {str(key): str(value) for key, value in (raw.get("guides") or {}).items()}
    sub_items = {
        row["id"]: tuple((str(s["id"]), str(s.get("name") or s["id"]), str(s["rubric_item"])) for s in row["sub_items"])
        for row in rows if row.get("sub_items")
    }
    rubric = {}
    for row in rows:
        if row.get("rubric_item"):
            rubric[row["id"]] = str(row["rubric_item"])
        elif row["id"] in sub_items:  # 유형별 문장을 하나로 이어 쓴다 (기준 문서 전체를 보여 줄 때)
            rubric[row["id"]] = " ".join(f"[{name}] {item}" for _, name, item in sub_items[row["id"]])
        else:
            rubric[row["id"]] = str(row["question"])
    return Criteria(
        version=str(raw.get("version") or version),
        stages=stages,
        guides=guides,
        path=path,
        rubric=rubric,
        free=tuple(str(x) for x in raw.get("free") or []),
        boundary_cases=tuple(str(x) for x in raw.get("boundary_cases") or []),
        sub_items=sub_items,
    )
