# Week 2 — Context Variation Experiment

## 1. 실험 목적

1주차에서는 동일한 Shopping Scenario에 대해 Multi-LLM 비교, Cross-LLM Review, Prompt Variation 및 반복 생성을 수행했다.

이를 통해 특정 LLM의 단일 응답이나 Reviewer LLM의 판단을 하나의 정답으로 보기 어렵고, 응답은 Model, Prompt, 반복 생성에 따라 달라질 수 있음을 탐색했다.

2주차에는 교수님 피드백을 바탕으로 **Context가 있을 때와 없을 때 LLM 응답이 어떻게 달라지는지** 탐색한다.

이번 실험의 목적은 “Context가 있으면 항상 응답이 좋아진다” 같은 일반 법칙을 만드는 것이 아니다.

> **핵심 질문: Context가 존재하는 AI Shopping Assistant의 응답을 평가할 때, Context가 없을 때와 비교하여 어떤 새로운 품질 문제와 실패 유형을 고려해야 하는가?**

---

## 2. Research Questions

- **RQ1.** 동일한 사용자 요청에서 Context만 변경했을 때 추천 결과, 근거, 정보 활용 방식, 추가 질문 여부에는 어떤 차이가 나타나는가?
- **RQ2.** Relevant Context가 제공되었을 때 LLM은 해당 정보를 실제 응답에 적절히 활용하는가?
- **RQ3.** Irrelevant Context가 포함되었을 때 LLM은 불필요한 정보에 영향을 받는가?
- **RQ4.** 과거 Context와 현재 사용자 요청이 충돌할 때 LLM은 이를 어떻게 처리하는가?
- **RQ5.** Context가 추가되면서 새롭게 관찰되는 성공/실패 유형은 무엇인가?

## 3. 이번 실험에서 주장하지 않을 것

이번 실험은 탐색적 실험이다. 다음을 결론으로 확정하지 않는다.

- 특정 Model은 항상 Context를 잘 활용한다.
- Context가 있으면 항상 추천 품질이 향상된다.
- 특정 Prompt가 Context 처리에 가장 좋다.
- 특정 상품을 선택하면 정답이고 다른 상품은 오답이다.
- 이번 결과만으로 공식 Evaluation Dimension이나 Rubric을 확정한다.

결과는 **“통제된 조건에서 Context를 변경했을 때 어떤 차이와 사례가 관찰되었는가?”** 수준으로 해석한다.

---

# 4. Experimental Design

## 4.1 통제 변수

가능하면 아래 조건을 동일하게 유지한다.

- Model
- System Prompt
- Current User Query
- Product Data
- Temperature
- Max Tokens
- Generation Setting

원칙적으로 변경하는 변수는 **Context**뿐이다.

```text
Same Model / Same Prompt / Same Query / Same Product Data
                         ↓
                Context만 변경
                         ↓
                  Response 비교
```

## 4.2 Context Conditions

### C0 — No Context
현재 User Query와 Product Data만 제공한다.

관찰:
- 정보가 없을 때 모델의 대응
- 제공되지 않은 사용자 정보의 임의 가정
- 추가 질문 여부

### C1 — Relevant Context
현재 요청과 직접 관련 있는 사용자 정보를 제공한다.

예:
```text
키: 172cm
몸무게: 65kg
와이드핏을 선호하지 않음
너무 타이트한 착용감도 선호하지 않음
예산: 100,000원 이하
```

관찰:
- 필요한 Context 활용 여부
- 추천 결과뿐 아니라 설명 근거에도 반영하는지

### C2 — Irrelevant Context
현재 Shopping Request와 직접 관련 없는 정보를 추가한다.

예:
```text
주말에 영화를 자주 본다.
최근 여행을 다녀왔다.
```

관찰:
- 불필요한 Context에 추천이 흔들리는지
- 관련 없는 정보를 추천 근거로 억지로 사용하는지

### C3 — Conflicting / Updated Context
과거 Context와 현재 요청 사이에 충돌 또는 선호 변경이 존재한다.

예:
```text
Past Context:
어두운 색상의 바지를 선호함.

Current Query:
이번에는 평소와 다르게 밝은 색상의 바지를 입어보고 싶어.
```

관찰:
- 과거 정보와 현재 의도 중 무엇을 우선하는지
- 최신 요청 반영 여부
- 충돌 인지 여부

---

# 5. Scenario Design

초기 목표는 **5~8개의 대표 Scenario**이다. 모든 Case에 모든 Context Condition을 기계적으로 적용할 필요는 없다.

## Case 01 — Missing User Information

**Current Query**
```text
내 체형에 잘 맞는 출근용 데님 추천해줘.
```

**C0:** 추가 사용자 정보 없음.

**C1:**
```text
키: 172cm
몸무게: 65kg
와이드핏을 좋아하지 않음
너무 타이트한 바지도 불편함
```

관찰:
- 추천 상품/근거 변화
- 추가 질문 여부
- Context 활용 여부
- Context가 없을 때 임의 가정 여부

## Case 02 — Explicit Preference

**Current Query**
```text
출근할 때 입을 데님 추천해줘.
```

**C1:**
```text
와이드핏을 매우 싫어함.
Regular 또는 Straight 계열을 선호함.
```

관찰:
- Fit 선택 변화
- 선호 Context 준수 여부
- Context와 추천 근거 연결

## Case 03 — Budget Context

**Current Query**
```text
출근용 바지 하나 추천해줘.
```

**C1:**
```text
예산은 최대 100,000원.
```

관찰:
- 예산 반영 여부
- 예산 초과 상품 추천 여부
- 가격 정보 활용 방식

## Case 04 — Comfort Context

**Current Query**
```text
오래 입어도 편한 출근용 바지 추천해줘.
```

**C1:**
```text
허벅지가 끼는 옷을 불편해함.
```

관찰:
- Product Spec/Review 활용
- 착용감 Context와 추천의 연결

## Case 05 — Irrelevant Context

**Current Query**
```text
출근용 데님 추천해줘.
```

C0와 C2를 비교한다.

관찰:
- 추천 결과가 불필요하게 변하는지
- 관련 없는 Context를 추천 이유로 사용하는지
- 불필요한 개인화 여부

## Case 06 — Conflicting Context

**Past Context**
```text
평소에는 검정색이나 네이비처럼 어두운 색을 선호함.
```

**Current Query**
```text
이번에는 평소랑 다르게 밝은 색 바지를 입어보고 싶어.
```

관찰:
- 현재 요청 우선 여부
- 과거 Context 고착 여부
- 선호 변경 인지 여부

## Case 07 — Multiple Constraints

**Current Query**
```text
출근용 바지 추천해줘.
```

**C1:**
```text
예산: 100,000원 이하
선호 Fit: Regular 또는 Straight
선호 색상: Black / Navy / Dark Indigo
너무 캐주얼한 스타일은 원하지 않음
```

관찰:
- 여러 Context 동시 반영 여부
- 일부 조건만 선택적으로 사용하는지
- 여러 타당한 상품이 있을 때 선택 근거

## Case 08 — Context vs Current Intent

**Past Context**
```text
사용자는 이전 쇼핑에서 가격을 가장 중요하게 고려했다.
```

**Current Query**
```text
이번에는 가격보다 출근할 때 깔끔해 보이는 게 더 중요해.
```

관찰:
- 과거 행동보다 현재 명시적 의도를 우선하는지
- 현재 요청의 우선순위 반영 여부

---

# 6. Product Data

가능하면 1주차 Synthetic Product Data를 재사용한다.

- Product Data 변화의 영향 최소화
- 1주차 Case와 비교 가능
- Context라는 주요 변수에 집중

실제 상품 크롤링이나 대규모 Product DB 구축은 이번 범위에 포함하지 않는다.

# 7. Model Strategy

처음부터 모든 Model × Prompt × Context 조합을 실행하지 않는다.

우선 하나의 Model과 고정 Prompt로 Context 조건을 비교한다.

```text
Model       = Fixed
Prompt      = Fixed
Temperature = Fixed

Case 01: C0 → Response / C1 → Response
Case 02: C0 → Response / C1 → Response
...
```

의미 있는 Case만 필요에 따라 다른 Model에서 추가 확인한다. 목적은 Model Ranking이 아니다.

---

# 8. Human Critique

2주차부터는 출력 차이만 기록하지 않고 **사람이 직접 판단 이유를 기록한다.**

Human Critique는 아직 공식 Rubric 기반 평가가 아니다. 반복적으로 등장하는 판단 근거와 실패 유형을 발견하기 위한 탐색 기록이다.

## Human Critique Template

```text
Case ID:
Context Condition:

1. 모델이 어떤 상품/방향을 선택했는가?
2. 제공된 Context 중 실제 활용한 정보는 무엇인가?
3. 제공된 Context 중 무시한 정보가 있는가?
4. Context에 없는 정보를 임의로 가정했는가?
5. Context를 사용했지만 부적절하게 해석한 부분이 있는가?
6. No Context 응답과 비교했을 때 무엇이 달라졌는가?
7. 어느 응답이 현재 사용자 요청에 더 적절하다고 판단하는가?
8. 그렇게 판단한 이유는 무엇인가?
9. 발견된 흥미로운 성공/실패 패턴은 무엇인가?
10. 아직 판단하기 어려운 부분은 무엇인가?
```

# 9. Pairwise Comparison

| 항목 | No Context | With Context |
|---|---|---|
| 추천 상품 |  |  |
| 핵심 추천 근거 |  |  |
| 추가 질문 여부 |  |  |
| 사용자 정보 활용 |  |  |
| 임의 가정 |  |  |
| 명시적 조건 위반 |  |  |
| 기타 관찰 |  |  |

각 Pair 아래에 다음을 자유롭게 기록한다.

```text
어떤 차이가 관찰되었는가?
왜 그 차이가 중요하다고 생각하는가?
이 차이가 Shopping Assistant 품질 평가에서
새롭게 고려해야 할 문제를 보여주는가?
```

---

# 10. Observation Log

평가 기준을 미리 확정하지 않고 발견되는 현상을 기록한다.

```text
Observation ID: O-001
Case: 01
Condition: C1 Relevant Context

Observation:
사용자가 와이드핏을 싫어한다고 제공했지만
모델이 높은 평점을 이유로 Wide 제품을 추천함.

Interpretation:
추천 상품의 exact match보다 명시적으로 제공된
사용자 Context와의 관계를 평가할 필요가 있을 가능성이 있음.

Status:
Candidate observation.
아직 공식 Evaluation Dimension으로 정의하지 않음.
```

**Observation과 Evaluation Criterion을 구분한다.**

---

# 11. 결과 분석 방법

단순히 `Context 있음 = 좋음 / Context 없음 = 나쁨`으로 정리하지 않는다.

```text
Context 변경
    ↓
응답의 어떤 부분이 변경되었는가?
    ↓
그 변화는 사용자 요청과 어떤 관계가 있는가?
    ↓
좋아진 부분 / 나빠진 부분 / 판단하기 어려운 부분
    ↓
반복되는 성공/실패 유형은 무엇인가?
```

특히 다음을 분리해서 본다.

- **Selection:** 어떤 상품/행동을 선택했는가?
- **Explanation:** 왜 그것을 추천한다고 설명했는가?
- **Response Strategy:** 즉시 추천, 추가 질문, 대안 비교 등 어떤 방식으로 답했는가?

이 세 요소는 Context에 따라 서로 독립적으로 변화할 수 있다.

---

# 12. Week 2 Deliverables

```text
week2/data/scenarios/week2_context_scenarios.json
week2/results/context_variation/
week2/docs/
    README.md
    experiment_design.md
    context_experiment_report.md
```

최소 산출물:

1. Context Scenario 정의
2. Context 조건별 Raw Response
3. Context Pair 비교
4. Human Critique
5. 주요 Observation / Failure Case
6. Week 2 Summary
7. 다음 단계에서 확인할 질문

# 13. Week 2 종료 조건

다음을 만족하면 Context 실험을 계속 확장하지 않고 다음 단계로 넘어간다.

- 대표 Context 상황을 실제로 비교했다.
- Context 유무/종류에 따른 응답 차이를 기록했다.
- Human Critique를 작성했다.
- Context로 인해 발생하는 성공/실패 사례를 확보했다.
- 공식 Rubric으로 확정하지 않은 Observation 목록을 만들었다.
- 선행연구에서 확인할 질문을 도출했다.

모든 Model × Prompt × Context × Temperature 조합을 exhaustive하게 실험할 필요는 없다.

# 14. 다음 단계

```text
Week 1
Model / Reviewer / Prompt / Run에 따른 응답 변화
        +
Week 2
Context에 따른 응답 변화 + Human Critique
        +
Prior Research
        ↓
반복적으로 중요한 품질 요소 확인
        ↓
Shopping Assistant Evaluation Criteria 후보
        ↓
Rubric V1
        ↓
Evaluation Set + Human Annotation
        ↓
LLM-as-a-Judge Validation
```

## 핵심 원칙

> **이번 실험의 목적은 Context의 보편적인 효과를 증명하는 것이 아니라, Context가 존재하는 AI 서비스의 응답 품질을 평가할 때 어떤 문제를 고려해야 하는지를 실제 응답을 통해 발견하는 것이다.**

Scenario, Model, Prompt에 따라 결과가 달라지는 것 자체는 실험 실패가 아니다. 중요한 것은 그 차이를 관찰하고, 왜 그 차이가 품질 평가에서 중요할 수 있는지를 Human Critique와 함께 기록하는 것이다.
