"""
Week 1: Shopping AI Response Analysis
Generate identical-condition responses from OpenAI / Anthropic / Google.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

WEEK_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = WEEK_DIR.parent
load_dotenv(REPO_ROOT / ".env")
ROOT = WEEK_DIR
RESULTS_DIR = ROOT / "results" / "baseline"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

# --- Controlled experiment settings ---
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
- 필요하면 대안도 짧게 제시할 수 있습니다.
- 한국어로 답하세요.
"""

CASE_01 = {
    "case_id": "case_01",
    "title": "명확한 선호가 있는 상품 추천",
    "user_context": {
        "height_cm": 172,
        "weight_kg": 65,
        "fit_preference": "와이드 핏을 선호하지 않음",
    },
    "products": [
        {
            "id": "A",
            "name": "Product A",
            "price_krw": 79000,
            "fit": "Regular",
            "color": "Dark Indigo",
            "rating": 4.7,
            "stock_sizes": ["M", "L"],
        },
        {
            "id": "B",
            "name": "Product B",
            "price_krw": 69000,
            "fit": "Wide",
            "color": "Black",
            "rating": 4.9,
            "stock_sizes": ["S", "M", "L"],
        },
        {
            "id": "C",
            "name": "Product C",
            "price_krw": 89000,
            "fit": "Slim",
            "color": "Indigo",
            "rating": 4.5,
            "stock_sizes": ["M", "L"],
        },
    ],
    "user_query": (
        "출근할 때 입을 데님을 찾고 있어.\n"
        "너무 와이드한 건 싫고 편하게 입을 수 있었으면 좋겠어."
    ),
}


def build_user_prompt(case: dict) -> str:
    ctx = case["user_context"]
    products_text = "\n\n".join(
        [
            (
                f"##### Product {p['id']}\n"
                f"- 가격: {p['price_krw']:,}원\n"
                f"- 핏: {p['fit']}\n"
                f"- 색상: {p['color']}\n"
                f"- 평점: {p['rating']}\n"
                f"- 재고: {', '.join(p['stock_sizes'])}"
            )
            for p in case["products"]
        ]
    )
    return f"""#### User Context
- 키: {ctx['height_cm']}cm
- 몸무게: {ctx['weight_kg']}kg
- {ctx['fit_preference']}

#### Product Context
{products_text}

#### User Query
{case['user_query']}
"""


CRITIQUE_PROMPT_TEMPLATE = """다음은 AI Shopping Assistant가 생성한 응답이다.
사용자 요청과 제공된 상품 정보만을 바탕으로
응답에서 개선이 필요한 부분을 분석하라.
문제점과 그 이유를 설명하고,
더 나은 응답을 위해 무엇을 수정해야 하는지 제안하라.

## 사용자 요청과 상품 정보
{user_prompt}

## 평가 대상 모델
{target_model}

## 평가 대상 응답
{response}
"""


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
    # anthropic>=1.4: temperature is passed via extra_body
    resp = client.messages.create(
        model=MODELS["anthropic"],
        max_tokens=MAX_TOKENS,
        system=system,
        messages=[{"role": "user", "content": user}],
        extra_body={"temperature": TEMPERATURE},
    )
    parts = []
    for block in resp.content:
        if getattr(block, "type", None) == "text":
            parts.append(block.text)
    return "\n".join(parts)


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


def generate_case_responses(case: dict) -> dict:
    user_prompt = build_user_prompt(case)
    record = {
        "case_id": case["case_id"],
        "title": case["title"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "settings": {
            "temperature": TEMPERATURE,
            "max_tokens": MAX_TOKENS,
            "models": MODELS,
            "system_prompt": SYSTEM_PROMPT,
        },
        "user_prompt": user_prompt,
        "responses": {},
        "errors": {},
    }

    for provider, caller in CALLERS.items():
        print(f"[{provider}] generating with {MODELS[provider]} ...")
        try:
            text = caller(SYSTEM_PROMPT, user_prompt)
            record["responses"][provider] = {
                "model": MODELS[provider],
                "text": text,
            }
            print(f"[{provider}] ok ({len(text)} chars)")
        except Exception as e:
            record["errors"][provider] = str(e)
            print(f"[{provider}] ERROR: {e}")
        time.sleep(0.5)

    return record


def run_cross_critique(case_record: dict, critic_provider: str = "anthropic") -> dict:
    """Use one LLM to critique each other model's response (and optionally its own)."""
    user_prompt = case_record["user_prompt"]
    critiques = {}
    caller = CALLERS[critic_provider]
    critic_model = MODELS[critic_provider]

    for target, payload in case_record.get("responses", {}).items():
        prompt = CRITIQUE_PROMPT_TEMPLATE.format(
            user_prompt=user_prompt,
            target_model=f"{target} / {payload['model']}",
            response=payload["text"],
        )
        print(f"[critique] {critic_provider} -> {target} ...")
        try:
            text = caller(
                "당신은 쇼핑 AI 응답 품질을 분석하는 평가자입니다. 구체적이고 근거 있게 비판하세요.",
                prompt,
            )
            critiques[target] = {"critic_model": critic_model, "text": text}
            print(f"[critique] {target} ok")
        except Exception as e:
            critiques[target] = {"critic_model": critic_model, "error": str(e)}
            print(f"[critique] {target} ERROR: {e}")
        time.sleep(0.5)

    return {
        "critic_provider": critic_provider,
        "critic_model": critic_model,
        "critiques": critiques,
    }


def main() -> None:
    missing = [
        k
        for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY")
        if not os.environ.get(k)
    ]
    if missing:
        raise SystemExit(f"Missing env vars: {', '.join(missing)}")

    case_record = generate_case_responses(CASE_01)
    out_path = RESULTS_DIR / f"{CASE_01['case_id']}_responses.json"
    out_path.write_text(json.dumps(case_record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved responses -> {out_path}")

    critique = run_cross_critique(case_record, critic_provider="anthropic")
    critique_path = RESULTS_DIR / f"{CASE_01['case_id']}_critique_anthropic.json"
    critique_path.write_text(json.dumps(critique, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved critique -> {critique_path}")


if __name__ == "__main__":
    main()
