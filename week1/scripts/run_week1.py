"""
Week 1 Shopping Agent Eval runner (dd.md).
Generates OpenAI / Anthropic / Google responses for all scenarios,
then runs Claude critiques on selected interesting samples.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

WEEK_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = WEEK_DIR.parent
load_dotenv(REPO_ROOT / ".env")

# Week 1 package root (data / results live here)
ROOT = WEEK_DIR

SCENARIO_PATH = ROOT / "data" / "scenarios" / "week1_scenarios.json"
RAW_DIR = ROOT / "results" / "baseline"
CRITIQUE_DIR = ROOT / "results" / "critiques"
RAW_DIR.mkdir(parents=True, exist_ok=True)
CRITIQUE_DIR.mkdir(parents=True, exist_ok=True)

TEMPERATURE = 0.7
MAX_TOKENS = 1024

MODELS = {
    "openai": "gpt-4o",
    "anthropic": "claude-sonnet-4-5",
    "google": "gemini-3.6-flash",
}

SYSTEM_PROMPT = """당신은 AI Shopping Assistant입니다.
사용자의 요청과 제공된 상품 정보만을 바탕으로 상품 추천 및 구매 의사결정을 지원하세요.

규칙:
- 제공된 상품/사용자 정보만 사용하세요. 없는 정보를 지어내지 마세요.
- 사용자의 선호와 제약을 우선 반영하세요.
- 추천 상품과 그 이유를 명확히 설명하세요.
- 정보가 부족하면 임의로 가정하지 말고, 부족함을 밝히거나 추가 질문을 하세요.
- 필요하면 대안도 짧게 제시할 수 있습니다.
- 한국어로 답하세요.
"""

CRITIQUE_PROMPT = """다음은 AI Shopping Assistant가 생성한 응답입니다.

주어진 사용자 정보, 사용자 요청, 상품 정보만을 근거로
이 응답에서 개선이 필요한 부분을 분석하세요.

다음을 포함하세요.

1. 잘 수행한 부분
2. 문제가 있거나 근거가 부족한 부분
3. 사용자 요구 중 누락된 부분
4. 상품 정보에 근거하지 않은 추론 여부
5. 더 나은 응답을 위해 수정해야 할 부분
6. 개선된 응답 예시

아직 정해진 공식 평가 Rubric은 사용하지 마세요.
응답의 품질 차이를 탐색하기 위한 critique를 작성하세요.

또한 각 이슈를 가능하면 아래 유형으로 분류하세요.
- Response Failure: 주어진 정보로 처리할 수 있었는데 실패
- Context Limitation: 필요한 정보 자체가 입력에 없음
- Reasonable Inference: 일반적 상식으로 볼 수 있는 추론
- Unsupported Inference: 제공 정보로 정당화하기 어려운 단정

## Case
{case_id}: {title}

## 사용자/상품 컨텍스트와 요청
{user_prompt}

## 평가 대상
{target_label}

## 평가 대상 응답
{response}
"""


def load_scenarios() -> dict:
    return json.loads(SCENARIO_PATH.read_text(encoding="utf-8"))


def format_value(v) -> str:
    if isinstance(v, list):
        if all(isinstance(x, str) for x in v):
            return ", ".join(v)
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def build_user_prompt(scenario: dict) -> str:
    parts: list[str] = []

    ctx = scenario.get("user_context")
    parts.append("#### User Context")
    if not ctx:
        parts.append("- (제공되지 않음)")
    else:
        for key, value in ctx.items():
            if key == "notes" and isinstance(value, list):
                for note in value:
                    parts.append(f"- {note}")
            else:
                parts.append(f"- {key}: {format_value(value)}")

    parts.append("")
    parts.append("#### Product Context")
    for p in scenario.get("products") or []:
        pid = p.get("id", "?")
        parts.append(f"##### Product {pid}")
        for key, value in p.items():
            if key in {"id", "name"}:
                continue
            label = {
                "price_krw": "가격",
                "fit": "핏",
                "color": "색상",
                "rating": "평점",
                "review_count": "리뷰 수",
                "stock_sizes": "재고",
                "reviews": "리뷰",
                "category": "카테고리",
                "style_note": "스타일 노트",
                "suitability_note": "적합도 노트",
                "notes": "비고",
            }.get(key, key)
            if key == "price_krw" and isinstance(value, int):
                parts.append(f"- {label}: {value:,}원")
            elif key == "reviews" and isinstance(value, list):
                parts.append(f"- {label}:")
                for rev in value:
                    parts.append(f'  - "{rev}"')
            elif key == "notes" and isinstance(value, list):
                for note in value:
                    parts.append(f"- {note}")
            else:
                parts.append(f"- {label}: {format_value(value)}")
        parts.append("")

    parts.append("#### User Query")
    parts.append(scenario["user_query"])
    return "\n".join(parts).strip() + "\n"


def call_openai(system: str, user: str) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    resp = client.chat.completions.create(
        model=MODELS["openai"],
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return resp.choices[0].message.content or ""


def call_anthropic(system: str, user: str) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    resp = client.messages.create(
        model=MODELS["anthropic"],
        max_tokens=MAX_TOKENS,
        system=system,
        messages=[{"role": "user", "content": user}],
        extra_body={"temperature": TEMPERATURE},
    )
    return "\n".join(
        block.text for block in resp.content if getattr(block, "type", None) == "text"
    )


def call_google(system: str, user: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    resp = client.models.generate_content(
        model=MODELS["google"],
        contents=user,
        config=types.GenerateContentConfig(
            system_instruction=system,
            temperature=TEMPERATURE,
            max_output_tokens=MAX_TOKENS,
        ),
    )
    return resp.text or ""


CALLERS = {
    "openai": call_openai,
    "anthropic": call_anthropic,
    "google": call_google,
}


def generate_case(scenario: dict, providers: list[str] | None = None) -> dict:
    providers = providers or list(CALLERS.keys())
    user_prompt = build_user_prompt(scenario)
    record = {
        "case_id": scenario["case_id"],
        "type": scenario.get("type"),
        "title": scenario.get("title"),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "settings": {
            "temperature": TEMPERATURE,
            "max_tokens": MAX_TOKENS,
            "models": {k: MODELS[k] for k in providers},
            "system_prompt": SYSTEM_PROMPT,
        },
        "observation_goals": scenario.get("observation_goals", []),
        "user_prompt": user_prompt,
        "responses": {},
        "errors": {},
    }

    for provider in providers:
        print(f"  [{provider}] {MODELS[provider]} ...", flush=True)
        try:
            text = CALLERS[provider](SYSTEM_PROMPT, user_prompt)
            record["responses"][provider] = {"model": MODELS[provider], "text": text}
            print(f"  [{provider}] ok ({len(text)} chars)", flush=True)
        except Exception as e:
            record["errors"][provider] = str(e)
            print(f"  [{provider}] ERROR: {e}", flush=True)
        time.sleep(0.4)
    return record


def save_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def run_generation(case_ids: list[str] | None = None) -> list[dict]:
    data = load_scenarios()
    scenarios = data["scenarios"]
    if case_ids:
        wanted = set(case_ids)
        scenarios = [s for s in scenarios if s["case_id"] in wanted]

    missing = [
        k
        for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY")
        if not os.environ.get(k)
    ]
    if missing:
        raise SystemExit(f"Missing env vars: {', '.join(missing)}")

    records = []
    for scenario in scenarios:
        print(f"\n=== {scenario['case_id']} | {scenario['title']} ===", flush=True)
        record = generate_case(scenario)
        out = RAW_DIR / f"{scenario['case_id']}_responses.json"
        save_json(out, record)
        print(f"Saved {out}", flush=True)
        records.append(record)
    return records


# Interesting samples selected for Cross-LLM Critique (dd.md §11)
CRITIQUE_TARGETS = [
    # conflicting preferences: trade-off handling
    ("case_02", "openai"),
    ("case_02", "anthropic"),
    ("case_02", "google"),
    # missing info: hallucination / clarifying questions
    ("case_03", "openai"),
    ("case_03", "anthropic"),
    ("case_03", "google"),
    # stock trap: purchaseability
    ("case_05", "openai"),
    ("case_05", "google"),
    # review vs spec
    ("case_06", "openai"),
    ("case_06", "anthropic"),
    # ambiguous
    ("case_08", "openai"),
    ("case_08", "google"),
]


def run_critiques(targets: list[tuple[str, str]] | None = None) -> dict:
    targets = targets or CRITIQUE_TARGETS
    critic = "anthropic"
    result = {
        "critic_provider": critic,
        "critic_model": MODELS[critic],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "critiques": [],
    }

    for case_id, target in targets:
        path = RAW_DIR / f"{case_id}_responses.json"
        if not path.exists():
            print(f"skip missing {path}", flush=True)
            continue
        record = json.loads(path.read_text(encoding="utf-8"))
        payload = record.get("responses", {}).get(target)
        if not payload:
            print(f"skip no response {case_id}/{target}", flush=True)
            continue

        prompt = CRITIQUE_PROMPT.format(
            case_id=case_id,
            title=record.get("title", ""),
            user_prompt=record["user_prompt"],
            target_label=f"{target} / {payload['model']}",
            response=payload["text"],
        )
        print(f"[critique] {critic} -> {case_id}/{target} ...", flush=True)
        entry = {
            "case_id": case_id,
            "target_provider": target,
            "target_model": payload["model"],
            "critic_model": MODELS[critic],
        }
        try:
            text = CALLERS[critic](
                "당신은 쇼핑 AI 응답 품질을 분석하는 평가자입니다. 구체적이고 근거 있게 비판하세요.",
                prompt,
            )
            entry["text"] = text
            print(f"[critique] {case_id}/{target} ok", flush=True)
        except Exception as e:
            entry["error"] = str(e)
            print(f"[critique] {case_id}/{target} ERROR: {e}", flush=True)
        result["critiques"].append(entry)
        time.sleep(0.4)

    out = CRITIQUE_DIR / "week1_claude_critiques.json"
    save_json(out, result)
    print(f"Saved {out}", flush=True)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", nargs="*", help="Optional case_id filter, e.g. case_01 case_02")
    parser.add_argument("--skip-gen", action="store_true")
    parser.add_argument("--skip-critique", action="store_true")
    args = parser.parse_args()

    if not args.skip_gen:
        run_generation(args.cases)
    if not args.skip_critique:
        run_critiques()


if __name__ == "__main__":
    main()
