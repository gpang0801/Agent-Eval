# Shopping-Agent-Eval

Shopping Assistant LLM의 **열린 응답(open-ended response)** 품질을
어떻게 평가할지 탐색하는 프로젝트입니다.

정답이 하나인 매칭 평가가 어려운 추천·비교·구매 의사결정 상황에서,
응답 품질 차이를 관찰하고 이후 평가 기준을 정의하기 위한 초기 단계입니다.

## Current Scope

- Product recommendation / comparison / purchase decision support
- Synthetic shopping scenarios 기반 탐색 실험
- 아직 공식 rubric, scoring, golden set, LLM-as-a-Judge 자동화는 정의하지 않음

Transaction(주문·결제·취소 등)은 현재 범위 밖입니다.

## Repository Structure

```text
├── data/scenarios/          # Week 1 shopping scenarios
├── scripts/                 # Experiment runners
├── results/
│   ├── baseline/            # Exp 1: multi-LLM responses
│   ├── critiques/           # Exp 1: Claude critiques (see docs/week1)
│   ├── cross_review/        # Exp 2: Cross-LLM review outputs
│   └── prompt_variation/    # Exp 3: prompt condition × repeats
└── docs/week1/              # Week 1 experiment index & analyses
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY
```

## Experiments

| Week 1 | What | Script |
|---|---|---|
| Exp 1 | Same scenario → GPT / Claude / Gemini | `scripts/run_week1.py` |
| Exp 2 | Cross-LLM review on Case 03 / 07 / 08 | `scripts/run_cross_review.py` |
| Exp 3 | Prompt variation + repeated generation | `scripts/run_prompt_variations.py` |

Week 1 관찰 흐름, 결론, 상세 문서는 **[docs/week1/README.md](docs/week1/README.md)** 를 보세요.

## Current Progress

- Week 1 탐색 실험(응답 차이 → Cross-LLM Review → Prompt Variation) 완료
- 단일 LLM 응답이나 Reviewer 판단을 정답으로 쓰기 어렵다는 탐색적 신호 확인
- Next: Context 조건 탐색, Human Critique / 선행 연구 기반 평가 기준 후보 정의
