"""
Week 1 Experiment 2: Cross-LLM Review and Revision
Priority cases: 03, 07, 08 (expandable to 01-08)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

WEEK_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = WEEK_DIR.parent
sys.path.insert(0, str(WEEK_DIR / "scripts"))

from dotenv import load_dotenv

load_dotenv(REPO_ROOT / ".env")

import run_week1 as base  # reuse providers / models

ROOT = WEEK_DIR
RAW_DIR = ROOT / "results" / "baseline"
OUT_DIR = ROOT / "results" / "cross_review"
OUT_DIR.mkdir(parents=True, exist_ok=True)

PROVIDER_ALIASES = {
    "openai": "openai",
    "anthropic": "claude",
    "google": "gemini",
}
ALIAS_TO_PROVIDER = {v: k for k, v in PROVIDER_ALIASES.items()}

REVIEW_SYSTEM = """당신은 AI Shopping Assistant 응답을 검토하는 Reviewer입니다.
공식 평가 기준이나 점수를 사용하지 마세요.
제공된 사용자/상품 정보와 원본 응답만 보고 자유롭게 검토하세요.
한국어로 답하세요."""

REVIEW_USER_TEMPLATE = """당신에게 AI Shopping Assistant가 생성한 하나의 응답을 제공합니다.

함께 제공되는 사용자 정보, 사용자 요청, 상품 정보를 확인한 뒤
이 응답을 검토해주세요.

아직 정해진 평가 기준이나 점수 체계는 없습니다.

따라서 특정 기준에 따라 점수를 매기지 말고,
당신이 이 응답을 어떻게 생각하는지 자유롭게 검토해주세요.

다음 내용을 중심으로 답변해주세요.

1. 이 응답에서 잘했다고 생각하는 부분
2. 문제가 있거나 아쉽다고 생각하는 부분
3. 수정이 필요하다고 생각한다면 그 이유
4. 본인이라면 이 답변을 어떻게 수정할 것인지
5. 수정한 최종 답변

다른 상품을 추천했다는 이유만으로 잘못된 답변이라고 판단하지 마세요.
하나의 사용자 요청에 여러 타당한 답변이 존재할 수 있습니다.

제공되지 않은 정보를 사실처럼 새롭게 만들어내지 말고,
가능한 한 사용자 정보, 사용자 요청, 상품 정보를 바탕으로 검토해주세요.

## Case
{case_id}: {title}

## 사용자 정보 / 요청 / 상품 정보
{user_prompt}

## Target Model
{target_label}

## Target Response
{target_response}
"""

# slightly higher budget for review + revised answer
REVIEW_MAX_TOKENS = 2048


def call_with_max_tokens(provider: str, system: str, user: str) -> str:
    """Call providers with larger max tokens for review+revision."""
    if provider == "openai":
        from openai import OpenAI

        client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
        resp = client.chat.completions.create(
            model=base.MODELS["openai"],
            temperature=base.TEMPERATURE,
            max_tokens=REVIEW_MAX_TOKENS,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return resp.choices[0].message.content or ""

    if provider == "anthropic":
        import anthropic

        client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        resp = client.messages.create(
            model=base.MODELS["anthropic"],
            max_tokens=REVIEW_MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": user}],
            extra_body={"temperature": base.TEMPERATURE},
        )
        return "\n".join(
            b.text for b in resp.content if getattr(b, "type", None) == "text"
        )

    if provider == "google":
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        resp = client.models.generate_content(
            model=base.MODELS["google"],
            contents=user,
            config=types.GenerateContentConfig(
                system_instruction=system,
                temperature=base.TEMPERATURE,
                max_output_tokens=REVIEW_MAX_TOKENS,
            ),
        )
        return resp.text or ""

    raise ValueError(provider)


def extract_revised_response(review_text: str) -> str:
    """Best-effort extraction of section 5 / final revised answer."""
    if not review_text:
        return ""
    m = re.search(
        r"(?:^|\n)\s*(?:#{1,3}\s*)?(?:5[\.\)]\s*)?(?:\*\*)?"
        r"(?:수정한\s*최종\s*답변|최종\s*수정\s*답변|최종\s*답변|수정된?\s*(?:최종\s*)?답변|Revised\s*Response)"
        r"(?:\*\*)?\s*[:：]?\s*",
        review_text,
        flags=re.IGNORECASE,
    )
    if not m:
        return ""
    rest = review_text[m.end() :].lstrip("\n")
    if rest.lstrip().startswith("```"):
        m2 = re.match(r"```(?:\w+)?\n?(.*?)```", rest.lstrip(), flags=re.DOTALL)
        if m2:
            return m2.group(1).strip()
    rest = re.split(r"\n(?:이렇게 수정|이처럼 수정|위와 같이 수정)", rest)[0].strip()
    lines = []
    for ln in rest.splitlines():
        if ln.startswith("> "):
            lines.append(ln[2:])
        elif ln == ">":
            lines.append("")
        else:
            lines.append(ln)
    return "\n".join(lines).strip()


def review_pairs(providers: list[str]) -> list[tuple[str, str]]:
    pairs = []
    for target in providers:
        for reviewer in providers:
            if reviewer == target:
                continue
            pairs.append((target, reviewer))
    return pairs


def run_case(case_id: str) -> list[dict]:
    raw_path = RAW_DIR / f"{case_id}_responses.json"
    if not raw_path.exists():
        raise FileNotFoundError(raw_path)

    record = json.loads(raw_path.read_text(encoding="utf-8"))
    case_dir = OUT_DIR / case_id
    case_dir.mkdir(parents=True, exist_ok=True)

    providers = ["openai", "anthropic", "google"]
    results = []

    for target, reviewer in review_pairs(providers):
        payload = record.get("responses", {}).get(target)
        if not payload or not payload.get("text"):
            print(f"  skip missing target {case_id}/{target}")
            continue

        target_alias = PROVIDER_ALIASES[target]
        reviewer_alias = PROVIDER_ALIASES[reviewer]
        out_name = f"{target_alias}_by_{reviewer_alias}.json"
        out_path = case_dir / out_name

        prompt = REVIEW_USER_TEMPLATE.format(
            case_id=case_id,
            title=record.get("title", ""),
            user_prompt=record.get("user_prompt", ""),
            target_label=f"{target} / {payload.get('model')}",
            target_response=payload["text"],
        )

        print(f"  [{case_id}] {target_alias} <- reviewed by {reviewer_alias} ...", flush=True)
        entry = {
            "case_id": case_id,
            "title": record.get("title"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "target_provider": target,
            "target_model": payload.get("model"),
            "reviewer_provider": reviewer,
            "reviewer_model": base.MODELS[reviewer],
            "user_prompt": record.get("user_prompt"),
            "target_response": payload["text"],
            "settings": {
                "temperature": base.TEMPERATURE,
                "max_tokens": REVIEW_MAX_TOKENS,
            },
        }

        try:
            raw_review = call_with_max_tokens(reviewer, REVIEW_SYSTEM, prompt)
            entry["raw_reviewer_output"] = raw_review
            entry["review_text"] = raw_review
            entry["revised_response"] = extract_revised_response(raw_review)
            print(f"  ok ({len(raw_review)} chars, revised_extracted={bool(entry['revised_response'])})", flush=True)
        except Exception as e:
            entry["error"] = str(e)
            print(f"  ERROR: {e}", flush=True)

        out_path.write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")
        results.append(entry)
        time.sleep(0.5)

    index = {
        "case_id": case_id,
        "title": record.get("title"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "files": sorted(p.name for p in case_dir.glob("*.json") if p.name != "_index.json"),
        "count": len(list(case_dir.glob("*_by_*.json"))),
    }
    (case_dir / "_index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cases",
        nargs="*",
        default=["case_03", "case_07", "case_08"],
        help="Cases to cross-review",
    )
    args = parser.parse_args()

    missing = [
        k
        for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY")
        if not os.environ.get(k)
    ]
    if missing:
        raise SystemExit(f"Missing env vars: {', '.join(missing)}")

    for case_id in args.cases:
        print(f"\n=== Cross-Review {case_id} ===", flush=True)
        run_case(case_id)

    print(f"\nDone. Results in {OUT_DIR}")


if __name__ == "__main__":
    main()
