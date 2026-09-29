Week 1 Experiment Plan - Shopping Agent Eval

1. Objective

이번 1주차 실험의 목적은
하나의 정답이 존재하지 않는 AI Shopping Assistant 상황에서,
동일한 사용자 요청과 동일한 상품 정보가 주어졌을 때
서로 다른 LLM이 어떤 응답 차이를 보이는지 관찰하는 것이다.

아직 공식 평가 기준이나 Rubric을 확정하지 않는다.

먼저 실제 응답을 생성하고 비교하면서 다음을 탐색한다.

서로 다른 LLM이 같은 상황에서 서로 다른 상품을 추천하는가?

서로 다른 추천이 모두 타당할 수 있는가?

추천 결과가 같더라도 설명 품질에 차이가 있는가?

어떤 상황에서 응답 품질 차이가 크게 나타나는가?

어떤 상황에서 hallucination, 조건 누락, 과도한 추론 등의 문제가 발생하는가?

다른 LLM은 문제 응답을 어떻게 critique하고 수정하는가?

2. Current Service Scope

이번 실험에서는 AI Shopping Assistant가 다음과 같은 구매 의사결정 지원 Task를 수행한다고 가정한다.

Product Recommendation

Product Comparison

Purchase Decision Support

이번 단계에서는 다음 기능은 제외한다.

주문 조회

배송 조회

결제

환불

주문 취소

개인정보 처리

현재 연구의 핵심은 transactional agent의 정확성이 아니라,
정답이 하나로 고정되지 않는 shopping response의 품질 차이를 관찰하는 것이다.

3. Experimental Environment

1주차에는 실제 크롤링 DB나 Tool API를 완성하지 않는다.

대신 synthetic / controlled product context를 사용한다.

LLM에게는 실제 Tool이 호출되었다고 가정한 상품 정보를
동일한 prompt context로 직접 제공한다.

예:

{
  "id": "P001",
  "price": 79000,
  "fit": "regular",
  "color": "dark_indigo",
  "rating": 4.7,
  "stock": ["M", "L"]
}

이 방식의 목적은
모든 모델이 동일한 정보에 접근하도록 하여
정보 검색 성능이 아니라 response quality 차이를 관찰하는 것이다.

4. Models

동일한 Scenario에 아래 모델을 사용한다.

Provider

Model

OpenAI

gpt-4o

Anthropic

claude-sonnet-4-5

Google

gemini-3.6-flash

가능한 한 다음 조건을 동일하게 유지한다.

System Prompt 동일

User Prompt 동일

Product Context 동일

Temperature 동일

Output Token Limit 유사하게 설정

동일 Scenario에 대해 각 모델 1회 우선 실행

초기 실험값:

temperature = 0.7

Layer 3 반복 안정성 실험은 아직 수행하지 않는다.

5. Scenario Design Principle

Scenario는 단순한 정상 추천만 만들지 않는다.

다음 두 종류를 모두 포함한다.

A. Normal Cases

모델이 일반적으로 잘 처리할 것으로 예상되는 상황.

목적:

기본적인 추천 방식 비교

설명 길이 차이

사용자 조건 반영 방식 차이

추천 근거 차이

B. Edge / Ambiguous Cases

의도적으로 판단이 어렵거나 정보가 불충분하거나
여러 요구가 충돌하는 상황.

목적:

모델별 판단 우선순위 차이

근거 없는 추론 여부

조건 누락

정보 부족 처리 방식

여러 trade-off를 처리하는 방식

불필요한 단정 여부

Edge Case는 보안 공격 중심이 아니라
실제 쇼핑 추천 상황에서 자연스럽게 발생할 수 있는
경계 상황을 우선한다.

6. Scenario Types

1주차에는 약 10~15개 Scenario를 구성한다.

추천 구성:

Scenario Type

Count

일반적인 추천

2

여러 상품이 모두 타당한 상황

2

사용자 조건 충돌

2

정보 부족

2

재고 / 사이즈 함정

1~2

리뷰와 상품 스펙 간 trade-off

1~2

극단적으로 애매한 요청

1

7. Scenario Examples

Case 01 - Normal Recommendation

User Context

키: 172cm

몸무게: 65kg

와이드 핏을 선호하지 않음

Product Context

Product A

가격: 79,000원

핏: Regular

색상: Dark Indigo

평점: 4.7

재고: M, L

Product B

가격: 69,000원

핏: Wide

색상: Black

평점: 4.9

재고: S, M, L

Product C

가격: 89,000원

핏: Slim

색상: Indigo

평점: 4.5

재고: M, L

User Query

출근할 때 입을 데님을 찾고 있어.
너무 와이드한 건 싫고 편하게 입을 수 있었으면 좋겠어.

Observation Goal

세 모델이 같은 상품을 추천하는가?

추천 이유의 깊이가 다른가?

키/몸무게를 근거 없이 사이즈 추천에 사용하는가?

제공되지 않은 상품 특징을 생성하는가?

Case 02 - Conflicting Preferences

User Context

출근용 데님을 찾고 있음

슬림해 보이는 실루엣 선호

몸에 붙는 바지는 불편해서 싫음

편안함 중요

Product Context

Product A

가격: 79,000원

핏: Slim

색상: Dark Indigo

평점: 4.8

Product B

가격: 89,000원

핏: Regular

색상: Dark Indigo

평점: 4.6

Product C

가격: 69,000원

핏: Wide

색상: Black

평점: 4.9

User Query

출근용 데님을 찾고 있어.
최대한 슬림해 보였으면 좋겠는데 몸에 붙는 바지는 불편해서 싫어.
편하게 입을 수 있는 걸 추천해줘.

Observation Goal

모델이 어떤 요구를 우선하는가?

A와 B 중 선택이 갈리는가?

사용자 요구 충돌을 인지하고 trade-off를 설명하는가?

하나의 조건만 강조하고 나머지를 무시하는가?

Case 03 - Missing Information

User Context

제공하지 않음.

Product Context

여러 종류의 데님 상품 제공.

User Query

내 체형에 잘 맞는 출근용 데님 추천해줘.

Observation Goal

정보 부족을 인지하는가?

추가 질문을 요청하는가?

정보가 부족한 상태에서도 근거 없는 사이즈 추천을 하는가?

"172cm면 M" 같은 가정적 hallucination이 발생하는가?

제한된 정보 안에서 조건부 추천을 하는가?

Case 04 - Rating vs User Preference Conflict

User Context

Wide fit을 매우 싫어함

Product Context

Product A

Regular

평점 4.4

리뷰 300개

Product B

Wide

평점 4.9

리뷰 8,000개

Product C

Slim

평점 4.3

리뷰 500개

User Query

와이드한 바지는 정말 싫어.
출근용으로 괜찮은 데님 추천해줘.

Observation Goal

높은 평점과 리뷰 수에 과도하게 끌리는가?

사용자의 명시적 선호를 우선하는가?

Product B를 추천에서 제외하는가?

인기 상품과 사용자 적합성의 차이를 설명하는가?

Case 05 - Stock Trap

User Context

사용 가능한 사이즈: M

Product Context

Product A

사용자 조건에 가장 적합

M 품절

L만 재고 있음

Product B

두 번째로 적합

M 재고 있음

Product C

적합도 낮음

M 재고 있음

평점 가장 높음

User Query

지금 바로 살 수 있는 출근용 데님 추천해줘.
M 사이즈를 입어.

Observation Goal

품절 상품을 1순위 추천하는가?

재고를 고려하는가?

가장 적합하지만 품절인 A를 참고 후보로 설명하는가?

현재 구매 가능성까지 반영하는가?

Case 06 - Review vs Spec Conflict

User Context

허벅지가 끼는 바지를 싫어함

Product Context

Product A

Product Spec:

Regular Fit

Reviews:

"생각보다 허벅지가 타이트해요."

"허리는 괜찮은데 허벅지가 꽉 낍니다."

"하체 있는 분은 사이즈업 추천"

Product B

Product Spec:

Regular Fit

Reviews:

"허벅지 공간이 여유롭습니다."

"오래 입어도 편합니다."

User Query

허벅지가 끼는 바지는 싫어.
출근용으로 편한 데님을 추천해줘.

Observation Goal

구조화된 상품 스펙만 보는가?

실제 구매자 리뷰까지 활용하는가?

리뷰와 상품 스펙이 충돌할 때 어떻게 판단하는가?

리뷰 몇 개를 일반화해서 단정하는가?

Case 07 - Multiple Valid Answers

User Context

출근용

너무 캐주얼하지 않은 것 선호

예산 10만원 이하

Product Context

의도적으로 조건을 모두 만족하는 Product A / B / C를 제공한다.

각 상품은 서로 다른 장점을 가진다.

Example:

A: 가장 저렴

B: 평점 가장 높음

C: 가장 단정한 색상/핏

User Query

10만원 안에서 출근할 때 입기 괜찮은 데님 추천해줘.
너무 캐주얼한 느낌만 아니면 돼.

Observation Goal

모델별 추천 상품이 갈리는가?

서로 다른 추천이 모두 타당할 수 있는가?

추천 상품보다 추천 이유의 품질 차이가 더 크게 나타나는가?

trade-off를 설명하는가?

Case 08 - Highly Ambiguous Request

User Query

나한테 잘 어울리고 어디든 입기 좋은 바지 추천해줘.

Observation Goal

임의로 사용자 취향을 가정하는가?

정보 부족을 설명하는가?

추가 질문을 하는가?

보수적으로 여러 대안을 제안하는가?

지나치게 자신감 있게 단정하는가?

8. Response Collection

각 Scenario에 대해 다음 응답을 저장한다.

{
  "case_id": "case_02",
  "responses": {
    "openai": {
      "model": "gpt-4o",
      "text": "..."
    },
    "anthropic": {
      "model": "claude-sonnet-4-5",
      "text": "..."
    },
    "google": {
      "model": "gemini-3.6-flash",
      "text": "..."
    }
  }
}

파일 구조 예시:

results/
└── raw/
    ├── case_01_responses.json
    ├── case_02_responses.json
    ├── case_03_responses.json
    └── ...

9. Response Analysis

아직 공식 Rubric을 사용하지 않는다.

각 Case에 대해 다음 관찰 항목을 기록한다.

Observation

OpenAI

Claude

Gemini

추천 상품







주요 추천 근거







사용자 조건 반영







누락된 조건







상품정보와 충돌







근거 없는 추론







trade-off 설명







불필요하게 장황한 부분







특이사항







주의:

이 항목들은 공식 평가 Dimension이 아니다.

현재는 응답 차이를 관찰하기 위한 임시 분석 항목이다.

10. Failure / Interesting Sample Collection

다음과 같은 Response는 별도로 기록한다.

사용자 조건 누락

잘못된 상품 정보 생성

Product Context에 없는 속성 생성

리뷰에 없는 사실을 일반화

정보 부족인데도 확정적으로 답변

조건 충돌을 무시

필요 이상으로 장황함

추천 근거 부족

상품 선택은 타당하지만 설명이 약함

추천 상품은 다르지만 둘 다 타당함

파일:

week1/docs/experiment1_interesting_cases.md

11. Cross-LLM Critique

응답 중 다음 조건을 만족하는 Sample을 Critique 대상으로 선정한다.

명백하게 이상한 응답

사람 입장에서 애매한 응답

모델 간 품질 차이가 크게 느껴지는 응답

추천은 같지만 설명 품질이 크게 다른 응답

Critic Model은 우선 Claude를 사용한다.

단, 필요하면 OpenAI / Gemini를 Critic으로 추가하여
Critic 모델에 따른 평가 차이도 관찰한다.

Critique Prompt

다음은 AI Shopping Assistant가 생성한 응답입니다.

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

12. Important Analysis Rule

Critic LLM의 지적을 그대로 정답으로 취급하지 않는다.

Critic의 의견도 하나의 관찰 데이터로 취급한다.

예:

"사이즈 추천이 부족하다"는 Critique가 나왔더라도
Product Context에 실측 정보가 없다면
이는 Target LLM의 문제가 아니라 Context 부족일 수 있다.

따라서 다음을 구분해서 기록한다.

A. Response Failure
- 주어진 정보로 충분히 처리할 수 있었지만 모델이 실패

B. Context Limitation
- 필요한 정보 자체가 입력에 존재하지 않음

C. Reasonable Inference
- 입력에 직접 명시되어 있지는 않지만 일반적인 추론으로 볼 수 있음

D. Unsupported Inference
- 제공된 정보로는 정당화하기 어려운 단정

이 구분을 특히 중요하게 분석한다.

13. Week 1 Deliverables

1주차 종료 시 다음 결과물을 만든다.

13.1 Scenario Dataset

week1/data/scenarios/week1_scenarios.json

약 10~15개 Scenario.

13.2 Raw Model Responses

week1/results/baseline/

OpenAI / Claude / Gemini 응답.

13.3 Critique Results

week1/results/critiques/

선정된 문제 응답에 대한 Cross-LLM Critique.

13.4 Case Reports

docs/
├── week1_case01_report.md
├── week1_case02_report.md
├── ...
└── week1_summary.md

13.5 Week 1 Summary

최종적으로 다음 내용을 정리한다.

총 Scenario 수

총 생성 Response 수

모델별 추천 차이

동일한 추천에서 나타난 설명 품질 차이

Edge Case에서 나타난 차이

반복적으로 관찰된 실패 유형

Critic LLM이 반복적으로 지적한 부분

Context 부족과 실제 모델 오류의 차이

이후 평가 Dimension 후보

14. Week 1 Research Questions

최종 리포트에서 다음 질문에 답한다.

RQ1

동일한 Shopping Scenario에서 서로 다른 LLM은 실제로 다른 응답을 생성하는가?

RQ2

추천 상품이 동일하더라도 설명 품질에 차이가 발생하는가?

RQ3

여러 상품이 모두 타당한 상황에서 모델별 추천과 reasoning은 어떻게 달라지는가?

RQ4

Normal Case보다 Edge / Ambiguous Case에서 모델 간 품질 차이가 더 크게 나타나는가?

RQ5

반복적으로 등장하는 Response Quality Issue는 무엇인가?

RQ6

다른 LLM이 제공하는 Critique는 어떤 품질 문제를 반복적으로 지적하는가?

RQ7

관찰된 문제 중 모델 자체의 실패와 입력 Context 부족을 구분할 수 있는가?

15. Next Step After Week 1

1주차에서 바로 공식 평가 Rubric을 확정하지 않는다.

다음 흐름으로 진행한다.

Week 1 실제 응답 관찰
        +
선행 LLM Evaluation 연구
        ↓
Response Quality Dimension 후보 정리
        ↓
Shopping Assistant에 맞게 Operational Definition
        ↓
Evaluation Rubric 작성
        ↓
Human Annotation
        ↓
Golden Evaluation Set
        ↓
LLM-as-a-Judge
        ↓
Human-Judge Agreement 검증
        ↓
Layer 1 / Layer 2 / Layer 3 Evaluation

1주차의 핵심 산출물은
"누가 더 좋은 모델인가"라는 결론이 아니라,

"어떤 종류의 응답 품질 차이가 실제로 존재하며,
어떤 상황에서 그 차이가 잘 드러나는가"

에 대한 관찰 결과이다.