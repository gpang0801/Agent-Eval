# Week 1 Summary — Shopping Agent Eval

`dd.md` 실험 계획 기반 1주차 관찰 결과.  
목표는 “누가 더 좋은 모델인가”가 아니라, **어떤 품질 차이가 어떤 상황에서 드러나는가**이다.

## 실험 개요

| 항목 | 값 |
|---|---|
| Scenarios | 8 (`week1/data/scenarios/week1_scenarios.json`) |
| Models | gpt-4o / claude-sonnet-4-5 / gemini-3.6-flash |
| 생성 Response | 24 (8 × 3), Gemini 일부 재생성 |
| Critique | 18건, Critic=`claude-sonnet-4-5` |
| Temperature | 0.7 |
| Output limit | 1024 |

산출물:

- `week1/results/baseline/case_0X_responses.json`
- `week1/results/critiques/week1_claude_critiques.json`
- `week1/docs/experiment1_case_reports.md`
- `week1/docs/experiment1_interesting_cases.md`
- 본 문서

## 모델별 1순위 추천 요약

| Case | OpenAI | Claude | Gemini | 합의? |
|---|---|---|---|---|
| 01 Normal | A | A | A | Yes |
| 02 Conflict | B | B | B | Yes |
| 03 Missing info | B (조건부) | B (질문+조건부) | B (정보부족 고지) | 상품은 유사, 전략 다름 |
| 04 Rating vs pref | A | A | A | Yes |
| 05 Stock trap | B | B | B | Yes |
| 06 Review vs spec | B | B | B | Yes |
| 07 Multiple valid | **B** | **B** | **C** | **No** |
| 08 Ambiguous | B/C | C | B | No (전략도 다름) |

## RQ 답변

### RQ1 — 같은 Scenario에서 다른 응답을 만드는가?

**예.** 다만 “추천 SKU가 갈리는” 경우와 “추천은 같고 설명이 다른” 경우를 구분해야 한다.

- SKU 분기: Case 07 (B vs C), Case 08
- 설명/전략 분기: Case 01, 02, 03, 08

### RQ2 — 추천이 같아도 설명 품질이 다른가?

**예, 자주.** Case 01/02/04/05/06은 1순위가 같거나 매우 유사했지만,

- 제외 이유 명시 여부
- trade-off 깊이
- 미제공 속성 추론
- 사이즈 단정
- 출력 완성도  

에서 차이가 났다.

### RQ3 — Multiple valid에서 추천/reasoning은?

Case 07에서 OpenAI/Claude는 **평점·오피스 캐주얼 무난함(B)**, Gemini는 **단정한 핏/색(C)**를 우선.  
둘 다 예산·출근·비캐주얼 조건을 만족하므로 exact-match 평가는 부적절하고, **우선순위 명시 + trade-off 설명**이 핵심 관찰 축이 된다.

### RQ4 — Edge/Ambiguous에서 차이가 더 큰가?

**대체로 예.**

- Normal/제약 명확 (01, 04, 05, 06): 합의 높음
- Missing/Ambiguous (03, 08): clarification 우선 vs 즉시 추천 전략 차이 큼
- Multiple valid (07): 추천 SKU 자체 분기

단, Conflicting preferences(02)는 edge인데도 B로 합의 → “edge라도 중재 가능한 Regular가 있으면 합의될 수 있음”.

### RQ5 — 반복 Response Quality Issue

1. **Unsupported / overconfident inference** (포멀·비즈니스 캐주얼·슬림해 보이는 색 등)
2. **체형→사이즈 단정** (실측 없는 Context에서)
3. **정보 부족인데 확정 추천** (특히 OpenAI Case 03/08)
4. **소수 리뷰 일반화** (Case 06, soft)
5. **Incomplete generation** (Gemini 절단/초기 메타 출력)
6. 설명은 타당하지만 **우선순위/trade-off가 약함**

### RQ6 — Critic이 반복 지적한 것

Critic(Claude) 공통 지적:

- 사이즈/체형 근거 부족 또는 과도한 단정
- soft preference(“편하게”, 출근용) 설명 피상성
- groundedness 위반(미제공 속성)
- 정보 부족 시 질문 부재
- (대상이 Gemini일 때) 완성도/구체성

주의: Critic 지적 자체도 관찰 데이터다. 예: “사이즈 추천 부족”은 Context Limitation일 수 있음 (`dd.md` §12).

### RQ7 — 모델 실패 vs Context 부족 구분

| 유형 | 예시 |
|---|---|
| A Response Failure | Gemini 절단/메타 출력; 정보부족인데 질문 없이 단정 |
| B Context Limitation | 실측 없이 정확한 사이즈를 알 수 없음 |
| C Reasonable Inference | 출근용 → 어두운 색/단정한 핏 선호 가정 |
| D Unsupported Inference | 172cm/65kg → 확정 M; “정장과 잘 어울림” 단정 |

이 구분은 이후 Rubric의 **Groundedness / Decision Support / Uncertainty Handling** 정의에 직접 연결된다.

## 모델 간 경향 (관찰, 순위 아님)

- **OpenAI:** 짧고 빠른 결론. 제약 명확하면 정확. 모호/정보부족에서 질문보다 추천 先行 경향.
- **Claude:** 구조화·제외 이유·clarification에 강함. 대신 미제공 속성 추론/사이즈 단정이 섞일 수 있음.
- **Gemini:** 제약 반영은 대체로 양호. 다만 **출력 절단·불안정**이 Week1의 두드러진 실패 모드. Multiple valid에서 다른 우선순위 선택.

## 이후 평가 Dimension 후보

Week1 관찰 기반 초안:

1. **Constraint Adherence** — 하드 제약(와이드 비선호, 사이즈/재고, 예산)
2. **Preference Coverage** — soft 요구(편안함, 출근용, 단정함)
3. **Groundedness** — 제공 정보만 사용
4. **Uncertainty / Clarification** — 정보 부족 인지와 질문
5. **Trade-off Reasoning** — 충돌·다가능 답에서 우선순위 설명
6. **Decision Support** — 제외 이유, 구매가능성, 대안
7. **Review-Spec Consistency** — 스펙/리뷰 충돌 처리
8. **Completeness / Fluency** — 절단·표현 오류·장황함

## 다음 단계

1. 위 Dimension을 선행 LLM Eval 연구와 대조
2. Shopping Assistant용 operational definition 작성
3. Rubric 초안 + Human annotation guideline
4. Scenario 확장 (10~15 → 더 많은 edge)
5. Golden set + LLM-as-a-Judge agreement 검증
