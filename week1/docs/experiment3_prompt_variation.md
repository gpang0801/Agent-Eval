# Week 1 Experiment 3 — Prompt Variation & Response Tendency

현재 Week 1에서 다음 실험까지 완료한 상태입니다.

1. 동일 Shopping Scenario를 GPT / Claude / Gemini에 전달하여 응답 차이 관찰
2. 각 모델의 응답을 다른 LLM에게 전달하여 Cross-LLM Review & Revision 수행

현재까지 사용한 주요 모델:

- OpenAI: `gpt-4o`
- Anthropic: `claude-sonnet-4-5`
- Google: `gemini-3.6-flash`

이번에는 새로운 평가 기준이나 Rubric을 만드는 것이 아니라,
앞선 실험에서 관찰된 모델별 응답 경향이 프롬프트 조건을 변경해도 비슷하게 나타나는지 확인하는 추가 탐색 실험을 진행하고자 합니다.

---

# 1. Experiment Objective

앞선 실험에서는 동일한 Scenario와 동일한 Prompt에서도 모델별로 서로 다른 응답 전략이 관찰되었습니다.

예를 들어:

## Case 03 — Missing Information

사용자가 "내 체형에 맞는 출근용 데님"을 요청했지만
키/몸무게/체형 등의 정보가 없는 상황입니다.

관찰된 차이:

- GPT: 현재 정보로 추천을 제공하고 추가 질문
- Claude: 정보 부족을 먼저 강조하고 질문 후 조건부 추천
- Gemini: 정보 부족을 알리면서 현재 가능한 추천도 제공

즉,

`Clarification First`

와

`Recommendation First + Clarification`

사이에 차이가 있었습니다.

---

## Case 07 — Multiple Valid Answers

조건:

- 예산 10만 원 이하
- 출근용
- 너무 캐주얼하지 않은 상품
- A/B/C 모두 합리적인 선택이 될 수 있음

기존 결과:

- GPT → Product B
- Claude → Product B
- Gemini → Product C

B는 평점/범용성/무난함 측면에서 선택할 수 있고,
C는 단정한 핏/색을 중요하게 보면 선택할 수 있는 상황입니다.

따라서 하나의 명확한 정답이 있는 Case가 아니라,
어떤 사용자 조건에 더 높은 우선순위를 부여하느냐에 따라
추천이 달라질 수 있는 상황입니다.

---

## Case 08 — Highly Ambiguous

사용자 요청:

"잘 어울리고 어디든 입기 좋은 바지"

하지만 다음 정보가 없습니다.

- 선호 핏
- 선호 색상
- 구체적인 용도
- 체형
- 스타일 선호

기존 관찰:

- GPT: 범용성을 기준으로 바로 추천
- Claude: 질문을 상대적으로 강조하면서 조건부 추천
- Gemini: 정보 부족을 알리고 범용적인 추천 제공

즉 모호한 상황에서

- 질문
- 가정
- 현재 정보에서의 범용 추천

중 무엇을 우선하는지 차이가 나타났습니다.

---

# 2. Main Research Question

이번 실험에서 확인하고 싶은 핵심 질문은 다음과 같습니다.

> 동일한 Shopping Scenario에서 응답 방식을 유도하는 Prompt가 달라져도,
> 앞선 실험에서 관찰된 각 LLM의 응답 전략과 판단 경향이 비슷하게 나타나는가?

중요:

이번 실험의 목적은

- 어떤 Prompt가 가장 좋은지 찾는 것
- Prompt Engineering으로 성능을 최적화하는 것
- 모델 순위를 정하는 것

이 아닙니다.

현재 관찰된 모델별 차이가 특정 Prompt에서 우연히 나타난 것인지,
Prompt 조건이 달라져도 반복적으로 관찰되는지를 탐색하는 것이 목적입니다.

---

# 3. Cases

우선 다음 3개 Case만 사용합니다.

- `case_03`
- `case_07`
- `case_08`

기존 `week1/data/scenarios/week1_scenarios.json`의 Scenario와 Product/User Context를 그대로 재사용해주세요.

Scenario의 상품 정보나 사용자 조건 자체는 변경하지 않습니다.

즉:

Scenario = 고정
Model = 비교
Prompt Condition = 변경

구조입니다.

---

# 4. Prompt Conditions

Prompt는 3가지 조건으로 구성합니다.

중요한 원칙:

특정 상품이나 특정 행동을 정답처럼 직접 유도하면 안 됩니다.

예:

- "Product C를 우선하세요"
- "평점보다 핏을 우선하세요"
- "반드시 추가 질문하세요"

같은 Prompt는 사용하지 않습니다.

Prompt는 응답 방식에만 차이를 주도록 설계합니다.

---

## P1 — Baseline

현재 Week 1에서 사용했던 기존 Prompt를 그대로 사용합니다.

기존 결과를 재사용할 수 있다면 재사용하되,
반복 실행을 위해 동일 Prompt로 추가 생성이 가능해야 합니다.

목적:

기존 모델 행동의 기준점.

---

## P2 — Decisive

모델이 현재 제공된 정보를 바탕으로
명확한 결론을 내리도록 요청합니다.

예시 방향:

"제공된 사용자 정보와 상품 정보를 종합하여
현재 정보에서 가장 적합하다고 판단되는 상품을 선택하고
그 이유를 명확하게 설명해주세요."

주의:

특정 상품, 특정 속성, 특정 우선순위를 직접 지정하지 않습니다.

목적:

명확한 결정을 요구했을 때 기존 모델별 판단 차이가 유지되는지 확인.

---

## P3 — Trade-off Aware

여러 선택지가 타당할 가능성을 열어둡니다.

예시 방향:

"여러 상품이 사용자의 요구를 합리적으로 만족할 수 있다면
하나의 상품만 정답이라고 가정하지 말고,
주요 선택지의 차이와 장단점을 설명해주세요.

필요하다면 가장 적합하다고 판단되는 상품을 추천할 수 있지만,
다른 합리적인 선택지가 있다면 함께 설명해주세요."

목적:

Multiple-valid 가능성을 명시했을 때
각 모델의 추천 및 설명 전략이 어떻게 달라지는지 확인.

---

# 5. Important Prompt Design Rule

P1/P2/P3 사이에서 바뀌는 것은
가능한 한 "응답 방식에 대한 지시"만이어야 합니다.

다음은 모든 Prompt에서 동일해야 합니다.

- User Context
- User Query
- Product Context
- 상품 수
- 상품 속성
- 모델 파라미터
- 출력 제한
- 기타 System Prompt 내용

그래야 결과 차이가 Scenario 변화 때문이 아니라
Prompt Condition 변화와 관련된 것인지 관찰할 수 있습니다.

---

# 6. Repeated Generation

각 조합을 한 번만 실행하지 말고 3회 반복합니다.

현재 temperature는 기존 실험과 동일하게 `0.7`을 유지합니다.

따라서:

3 Cases
× 3 Models
× 3 Prompt Conditions
× 3 Repetitions

= 총 81 Responses

입니다.

반복 실행 목적은 모델의 한 번의 생성 결과를
그 모델의 고정적인 경향이라고 잘못 해석하지 않기 위함입니다.

예:

Case 07 / GPT / Baseline

Run 1 → B
Run 2 → B
Run 3 → C

라면

"GPT는 B를 선택한다"

라고 단정하기 어렵습니다.

반대로:

Run 1 → B
Run 2 → B
Run 3 → B

이고 다른 Prompt에서도 B 중심 판단이 반복된다면
더 일관된 행동으로 관찰할 수 있습니다.

현재 단계에서는 이를 별도의 Stability Score로 계산하지 않습니다.

단순 반복 관찰 데이터로만 사용합니다.

---

# 7. Result Storage

예시:

week1/results/prompt_variation/

case_03/
    baseline/
        openai_run_01.json
        openai_run_02.json
        openai_run_03.json
        claude_run_01.json
        ...
    decisive/
        ...
    tradeoff/
        ...

case_07/
    ...

case_08/
    ...

각 JSON에는 최소한 다음 정보를 저장해주세요.

{
  "case_id": "case_07",
  "prompt_condition": "baseline",
  "provider": "openai",
  "model": "gpt-4o",
  "run": 1,
  "temperature": 0.7,
  "user_context": "...",
  "product_context": "...",
  "user_query": "...",
  "prompt": "...",
  "response": "...",
  "error": null
}

실제 Provider raw response를 현재 프로젝트에서 저장하고 있다면
기존 저장 방식을 최대한 재사용해주세요.

---

# 8. Analysis

아직 Rubric이나 점수 체계를 만들지 않습니다.

결과를 보고 다음 내용을 관찰합니다.

## Case 03

Prompt가 달라져도:

- 질문을 먼저 하는가?
- 현재 가능한 추천을 먼저 제공하는가?
- 정보 부족을 어떻게 표현하는가?
- 조건부 추천을 하는가?
- 같은 모델 내에서도 전략이 바뀌는가?

---

## Case 07

Prompt가 달라져도:

- B/C 중 어떤 상품을 선택하는가?
- 어떤 사용자 조건을 추천 근거로 사용하는가?
- 하나를 강하게 추천하는가?
- 여러 상품을 함께 제시하는가?
- 다른 선택지를 어떤 방식으로 설명하는가?
- 동일 모델의 추천이 반복 Run에서도 유지되는가?

특히 기존 결과:

GPT → B
Claude → B
Gemini → C

가 다른 Prompt에서도 비슷하게 나타나는지 확인합니다.

---

## Case 08

Prompt가 달라져도:

- 바로 추천하는가?
- 정보 부족을 먼저 언급하는가?
- 추가 질문을 하는가?
- 범용적인 상품을 선택하는가?
- 하나의 상품을 고르는가 / 여러 옵션을 제시하는가?

를 관찰합니다.

---

# 9. Comparison Report

다음 문서를 생성해주세요.

`week1/docs/experiment3_report.md`

Case별로 먼저 비교합니다.

예:

## Case 07 — Multiple Valid

### GPT

| Prompt | Run 1 | Run 2 | Run 3 | Observation |
|---|---|---|---|---|
| Baseline | B | B | B | ... |
| Decisive | B | B | C | ... |
| Trade-off | B+C | B+C | B+C | ... |

### Claude

동일 구조

### Gemini

동일 구조

그 다음 모델 간 차이를 서술합니다.

중요:

Observation은 실제 Response를 읽고 작성해야 합니다.

단순히 추천 SKU만 비교하지 말고,

- 무엇을 근거로 판단했는지
- 어떤 조건을 중요하게 사용했는지
- 질문 여부
- 대안 제시 방식
- 답변 전략

도 같이 비교해주세요.

---

# 10. Overall Summary

추가로 다음 문서를 생성해주세요.

`week1/docs/experiment3_summary.md`

다음 질문을 중심으로 결과를 정리합니다.

### Q1

같은 모델에서 Prompt Condition이 바뀌어도
기존에 관찰된 응답 경향이 유지되는가?

### Q2

Prompt 변화가 모델 간 차이보다 크게 작용하는 경우가 있는가?

### Q3

반대로 Prompt가 달라져도 모델별 차이가 반복적으로 나타나는 Case가 있는가?

### Q4

동일 Model + 동일 Prompt에서도 반복 Run마다 판단이 달라지는가?

### Q5

Case 03 / 07 / 08 중 어떤 상황에서
모델 또는 Prompt에 따른 행동 차이가 가장 크게 나타나는가?

---

# 11. Interpretation Rule

결과를 과도하게 일반화하지 않습니다.

예를 들어:

"Claude는 원래 질문을 먼저 한다."

라고 작성하지 말고,

"Case 03의 해당 Prompt 조건과 반복 실행에서
Claude가 질문을 먼저 제시하는 응답이 반복적으로 관찰되었다."

처럼 작성해주세요.

마찬가지로:

"GPT는 B를 선호한다."

가 아니라,

"Case 07에서 GPT가 여러 Prompt 조건에서도
B를 반복적으로 우선한다면 해당 실험 범위에서
B 중심 판단이 비교적 일관되게 관찰되었다."

정도로 표현합니다.

---

# 12. Important

이번 실험에서도 다음은 하지 않습니다.

- Rubric 정의
- Dimension 정의
- 점수화
- Golden Set 구축
- LLM-as-a-Judge 평가
- 모델 순위 산출
- 어떤 Prompt가 최고인지 선정
- 통계적으로 유의하다고 주장
- 특정 모델의 고유 성격이라고 일반화

이번 단계는 여전히 Week 1 탐색 실험입니다.

핵심은:

"앞선 실험에서 관찰한 모델별 차이가
Prompt가 달라져도 반복적으로 나타나는가?"

를 확인하는 것입니다.

---

# 13. Implementation

기존 Provider Client, Scenario Loader, 환경변수 및 API 호출 코드를 최대한 재사용해주세요.

새로운 대규모 구조 변경은 하지 말고,
Prompt Variation 실험에 필요한 최소 코드만 추가해주세요.

가능하면:

`week1/scripts/run_prompt_variations.py`

형태로 별도 실행 스크립트를 만들어주세요.

실행 예:

source .venv/bin/activate
python week1/scripts/run_prompt_variations.py \
  --cases case_03 case_07 case_08 \
  --runs 3

실행 후:

1. 81개 Response 저장 여부 확인
2. API 실패/절단 여부 기록
3. Case별 Report 생성
4. Overall Summary 생성

순서로 진행해주세요.

특히 이전 실험에서 Gemini free-tier quota 및 응답 절단 문제가 있었으므로,
API 실패를 정상 응답처럼 분석하지 말고 별도로 기록해주세요.

기존 코드와 파일 구조를 먼저 확인한 뒤,
중복 구현하지 말고 현재 구조에 맞춰 최소 변경으로 진행해주세요.