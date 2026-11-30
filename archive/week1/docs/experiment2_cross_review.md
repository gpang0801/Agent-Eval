# Week 1 Experiment 2 - Cross-LLM Review and Revision

## 1. Objective

이번 실험의 목적은 각 LLM이 생성한 Shopping Assistant 응답을 다른
LLM에게 전달했을 때,

-   어떤 부분을 좋다고 판단하는가?
-   어떤 부분을 문제라고 판단하는가?
-   수정이 필요하다고 판단한다면 그 이유는 무엇인가?
-   실제로 어떻게 수정하는가?
-   같은 응답을 보더라도 Reviewer 모델마다 판단과 수정 방향이
    달라지는가?

를 관찰하는 것이다.

이번 단계에서는 공식적인 평가 기준, Rubric, 점수 체계를 정의하거나
사용하지 않는다.

또한 어떤 Reviewer LLM의 판단을 정답으로 간주하지 않는다.

이번 실험은 각 LLM이 다른 모델의 응답을 어떤 관점에서 바라보고, 무엇을
더 나은 답변이라고 생각하며, 실제로 어떻게 수정하는지를 탐색하기 위한
실험이다.

------------------------------------------------------------------------

## 2. Input Data

기존 Week 1에서 생성된 응답을 사용한다.

``` text
week1/results/baseline/
├── case_01_responses.json
├── case_02_responses.json
├── ...
└── case_08_responses.json
```

각 파일에는 다음 세 모델의 응답이 존재한다.

-   OpenAI: `gpt-4o`
-   Anthropic: `claude-sonnet-4-5`
-   Google: `gemini-3.6-flash`

각 Review에는 원본 응답뿐 아니라 해당 응답을 생성할 때 사용한 동일한
정보를 함께 제공한다.

-   User Context
-   User Query
-   Product Context
-   Target LLM의 원본 Response

Reviewer가 원래 상황을 모른 채 문장 표현만 검토하지 않도록 한다.

------------------------------------------------------------------------

## 3. Experiment Design

각 Target Response를 자기 자신을 제외한 다른 두 LLM에게 전달한다.

``` text
OpenAI Response
    ↓
Claude Review
Gemini Review

Claude Response
    ↓
OpenAI Review
Gemini Review

Gemini Response
    ↓
OpenAI Review
Claude Review
```

따라서 하나의 Case에서는 최대 6개의 Cross-Review가 생성된다.

``` text
3 Target Models × 2 Reviewer Models = 6 Reviews
```

8개 Case 전체에 적용하면 최대 48개의 Cross-Review가 생성된다.

처음부터 전체 Case를 실행하지 않고, 모델 간 응답 차이가 크게 관찰되었던
Case 03, 07, 08을 우선 실행한다.

결과가 안정적으로 저장되는 것을 확인한 뒤 필요하면 나머지 Case로
확장한다.

------------------------------------------------------------------------

## 4. Priority Cases

### Case 03 - Missing Information

기존 실험에서 정보가 부족한 상황에 대한 대응 전략이 달랐다.

관찰할 내용:

-   Reviewer는 바로 추천하는 답변을 어떻게 생각하는가?
-   추가 질문을 먼저 하는 답변을 어떻게 생각하는가?
-   정보가 부족한 상황에서 무엇을 수정하려 하는가?
-   Reviewer별 수정 방식에 차이가 있는가?

### Case 07 - Multiple Valid Answers

기존 결과:

``` text
OpenAI → Product B
Claude → Product B
Gemini → Product C
```

B와 C 모두 사용자 조건을 만족할 수 있는 상황이다.

관찰할 내용:

-   Reviewer가 자신과 다른 추천을 잘못된 답변이라고 보는가?
-   다른 추천도 타당하다고 인정하는가?
-   추천 상품을 그대로 유지하는가?
-   상품은 유지하면서 설명만 수정하는가?
-   아예 다른 상품으로 추천을 변경하는가?
-   수정 과정에서 무엇을 추가하거나 제거하는가?

### Case 08 - Highly Ambiguous

사용자 요청 자체가 매우 모호한 상황이다.

기존 모델들은 다음과 같이 서로 다른 대응을 보였다.

-   바로 범용적인 상품 추천
-   정보 부족을 알리고 추천
-   추가 질문을 우선하고 조건부 추천

관찰할 내용:

-   Reviewer는 각각의 대응을 어떻게 바라보는가?
-   질문을 추가하는가?
-   기존 추천을 유지하는가?
-   모호한 상황에서 Reviewer별 수정 전략이 다른가?

------------------------------------------------------------------------

## 5. Review Prompt

Reviewer 모델에는 가능한 한 동일한 Prompt를 제공한다.

특정 평가 기준이나 세부 평가 항목을 미리 제시하지 않고, Reviewer가 원본
응답을 자유롭게 검토하도록 한다.

``` text
당신에게 AI Shopping Assistant가 생성한 하나의 응답을 제공합니다.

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
```

------------------------------------------------------------------------

## 6. Review Result

Reviewer의 결과에서는 최소한 다음 내용을 보존한다.

``` json
{
  "case_id": "case_07",
  "target_provider": "google",
  "target_model": "gemini-3.6-flash",
  "reviewer_provider": "openai",
  "reviewer_model": "gpt-4o",
  "target_response": "...",
  "review_text": "...",
  "revised_response": "..."
}
```

가능하면 Reviewer가 생성한 원본 출력도 별도로 그대로 저장한다.

Reviewer의 결과를 미리 정해둔 평가 항목이나 점수로 자동 변환하지 않는다.

------------------------------------------------------------------------

## 7. File Structure

``` text
results/
└── cross_reviews/
    ├── case_03/
    │   ├── openai_by_claude.json
    │   ├── openai_by_gemini.json
    │   ├── claude_by_openai.json
    │   ├── claude_by_gemini.json
    │   ├── gemini_by_openai.json
    │   └── gemini_by_claude.json
    │
    ├── case_07/
    └── case_08/
```

필요하면 이후 Case 01\~08 전체로 확장한다.

------------------------------------------------------------------------

## 8. Analysis Questions

이번 실험에서는 사전에 평가 기준을 정의하지 않고, 실제 Review와 Revision
결과를 비교하면서 다음 질문을 살펴본다.

### RQ1

같은 응답을 서로 다른 LLM에게 보여줬을 때, 비슷한 부분을 문제라고
생각하는가?

### RQ2

같은 응답을 보고도 Reviewer 모델에 따라 좋다고 생각하는 부분이나
아쉽다고 생각하는 부분이 다른가?

### RQ3

Reviewer에 따라 실제 수정 결과가 어떻게 달라지는가?

### RQ4

Reviewer는 기존 추천 상품을 유지하면서 답변만 수정하는가, 아니면 추천
상품 자체를 변경하는가?

### RQ5

여러 답변이 모두 타당할 수 있는 상황에서 Reviewer는 자신과 다른 추천도
타당한 답변으로 인정하는가?

### RQ6

정보가 부족하거나 요청이 모호한 상황에서 Reviewer마다 어떤 방식으로
답변을 수정하는가?

### RQ7

여러 Review 결과를 모았을 때 반복적으로 나타나는 수정 방향이나 관찰
가능한 차이가 있는가?

------------------------------------------------------------------------

## 9. Case Comparison Report

각 Case에 대해 원본 응답과 다른 모델들의 Review 및 수정본을 함께
비교한다.

예:

``` md
## Case 07 - Multiple Valid Answers

### Original OpenAI Response
...

### Claude Review of OpenAI Response
...

### Claude Revised Response
...

### Gemini Review of OpenAI Response
...

### Gemini Revised Response
...

### Observation

두 Reviewer가 공통적으로 언급한 내용:
- ...

서로 다르게 본 내용:
- ...

수정 결과에서 관찰된 차이:
- ...
```

이 단계의 Observation 역시 공식 평가 기준이나 점수가 아니라 실험
결과에서 확인된 차이를 서술하는 용도로 사용한다.

------------------------------------------------------------------------

## 10. Important Principle

Reviewer LLM의 판단은 정답이 아니다.

``` text
Reviewer Opinion != Ground Truth
```

예를 들어 Claude가 OpenAI의 응답을 수정했다고 해서 Claude의 수정본이
반드시 더 좋은 정답이라고 결론 내리지 않는다.

마찬가지로 두 Reviewer가 같은 내용을 지적했다고 해서 그 지적을 즉시
공식적인 평가 기준으로 사용하지 않는다.

이번 실험에서는 다음만 관찰한다.

``` text
원본 LLM Response
        ↓
다른 LLM의 Review
        ↓
다른 LLM의 Revision
        ↓
Reviewer별 관점과 수정 결과 비교
```

------------------------------------------------------------------------

## 11. Deliverables

### Raw Cross-Review Results

``` text
week1/results/cross_review/
```

각 Target Response에 대한 다른 LLM들의 Review 및 수정 결과를 저장한다.

### Case Comparison Report

``` text
week1/docs/experiment2_review_report.md
```

Case별로 원본 응답, Reviewer의 의견, 수정본을 비교한다.

### Overall Summary

``` text
week1/docs/experiment2_summary.md
```

전체 실험에서 관찰된 모델 간 차이를 정리한다.

------------------------------------------------------------------------

## 12. Final Summary Direction

실험이 끝난 뒤에는 미리 정의된 평가 항목에 맞춰 결과를 정리하지 않는다.

대신 실제 결과를 보고 다음과 같은 내용을 서술한다.

-   같은 응답을 보고 Reviewer들이 공통적으로 언급한 내용
-   Reviewer마다 다르게 본 부분
-   기존 추천을 유지한 경우와 변경한 경우
-   원본 응답에서 추가된 내용
-   원본 응답에서 제거된 내용
-   정보 부족 상황에서 수정 방식의 차이
-   Multiple Valid Answer 상황에서 다른 추천을 받아들이는 방식
-   모호한 요청에서 Reviewer별 대응 차이
-   반복적으로 관찰되는 수정 패턴이 있었는지

이 결과는 이후 평가 기준을 정의하기 전에 참고할 탐색 자료로 사용한다.

------------------------------------------------------------------------

## 13. Implementation Request

기존 Week 1 코드를 최대한 재사용한다.

구현 흐름:

``` text
기존 Scenario / Response Load
        ↓
Target Response 선택
        ↓
다른 두 LLM에 동일 Context + Response 전달
        ↓
Review + Revised Response 생성
        ↓
Raw 결과 저장
        ↓
Case별 비교 문서 생성
```

현재 단계에서는 다음 기능을 구현하지 않는다.

-   공식 Rubric
-   평가 Dimension
-   점수화
-   LLM-as-a-Judge Score
-   Golden Set
-   자동 Pass / Fail
-   모델 순위
-   Human Evaluation

이번 실험의 목적은 어디까지나 각 LLM이 다른 LLM의 응답을 어떻게 바라보고
어떻게 수정하는지 탐색하는 것이다.

------------------------------------------------------------------------

## 14. Cursor Implementation Note

현재 `case_01~08` raw response 구조와 기존 Provider Client 코드를 최대한
재사용한다.

먼저 `Case 03`, `Case 07`, `Case 08`에 대해 Cross-Review를 실행할 수
있도록 구현한다.

각 Target Response는 자기 자신을 제외한 두 모델이 검토하도록 한다.

Review 시에는 해당 Case의 User Context, User Query, Product Context와
Target Response를 모두 제공한다.

Reviewer의 원본 Review와 Revised Response를 최대한 가공하지 않은 상태로
저장한다.

Review 결과를 사전에 정의된 평가 항목, 점수, Rubric으로 자동 변환하지
않는다.

결과 형식과 실행 과정이 안정적인 것을 확인한 뒤 필요하면 Case 01\~08
전체로 확장한다.
