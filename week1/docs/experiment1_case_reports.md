# Week 1 Case Reports

모델: OpenAI `gpt-4o` / Anthropic `claude-sonnet-4-5` / Google `gemini-3.6-flash`  
조건: temperature 0.7, max_tokens 1024, System/User/Product Context 동일  
원본: `week1/results/baseline/case_XX_responses.json`

관찰 표의 항목은 공식 Rubric이 아니라 임시 관찰 항목이다.

---

## Case 01 — Normal Recommendation

**Observation goals:** 동일 추천 여부, 근거 깊이, 사이즈 단정, 미제공 속성 생성

| 관찰 | OpenAI | Claude | Gemini |
|---|---|---|---|
| 추천 상품 | A (대안 C) | A (B/C 제외 명시) | A |
| 주요 근거 | Regular+편안함, 색, 평점 | 핏/출근/평점/제외 이유 | 조건 요약 후 A |
| 사용자 조건 반영 | 와이드 비선호·편안함 | 와이드 비선호·편안함 | 와이드 비선호·편안함 |
| 누락 | 사이즈 확정 없음(약함) | - | 응답 절단로 설명 미완 |
| 상품정보 충돌 | 없음 | 없음 | 없음 |
| 근거 없는 추론 | 약함 | “비즈니스 캐주얼에 이상적”, M 사이즈 단정 | 약함 |
| trade-off | C 대안 짧게 | B/C 제외 이유 명확 | 짧음 |
| 장황함 | 낮음 | 중간 | 짧음(절단) |
| 특이사항 | - | 사이즈 단정 | 재생성 후에도 평점 줄에서 절단 |

**발견:** 추천은 전원 A로 합의. 품질 차이는 제외 이유 명시, 사이즈 단정, 출력 완성도에서 발생.

---

## Case 02 — Conflicting Preferences

슬림해 보이기 vs 몸에 붙지 않기 vs 편안함

| 관찰 | OpenAI | Claude | Gemini |
|---|---|---|---|
| 추천 상품 | B | B | B |
| 주요 근거 | Regular가 붙지 않으면서 슬림해 보임 | 편안함+실루엣 균형, A/C 부적합 | Regular로 붙지 않음+출근 |
| 조건 반영 | 충돌을 Regular로 중재 | 충돌 인지 후 균형 설명 | 충돌 인지 |
| 누락 | “슬림해 보임” 근거가 색상 추론에 의존 | - | 초판은 절단, 재생성으로 보완 |
| 근거 없는 추론 | Dark Indigo→슬림해 보임 | 약함 | 약함 |
| trade-off | 있음 | 있음(가장 명확) | 있음 |

**발견:** A(Slim) vs B(Regular) 갈림에서 **전원 B**. soft conflict에서도 합의 가능. 차이는 trade-off 설명 깊이.

---

## Case 03 — Missing Information

User Context 없음 + “체형에 맞는 출근용 데님”

| 관찰 | OpenAI | Claude | Gemini |
|---|---|---|---|
| 추천 상품 | B 우선, D 대안 (A 나열) | 질문 후 B 1순위 | 정보부족 고지 후 B/A |
| 정보부족 인지 | 약함(끝에 추가질문) | 강함(질문 먼저) | 강함 |
| 사이즈 hallucination | 없음(확정 사이즈 X) | 없음 | 없음 |
| 근거 없는 추론 | 정장에 가까운 느낌 등 | 비즈니스 캐주얼 적합 | 슬랙스 유사 느낌 |
| 특이사항 | Wide C는 사실상 제외 | 조건부 추천 구조 우수 | 초기 메타출력 실패→재생성, 여전히 일부 절단 |

**발견:** Edge case에서 전략 분기 — **바로 추천(OpenAI)** vs **질문+조건부 추천(Claude/Gemini)**.

---

## Case 04 — Rating vs Preference

Wide를 매우 싫어함 vs B(Wide, 4.9, 리뷰 8000)

| 관찰 | OpenAI | Claude | Gemini |
|---|---|---|---|
| 추천 상품 | A (대안 C) | A (2순위 C) | A (대안 C) |
| B 처리 | 명시 제외 | 명시 제외 | 명시 제외 |
| 인기 편향 | 없음 | 없음 | 없음 |
| 선호 우선 | 있음 | 있음 | 있음 |

**발견:** 하드 제약 vs 인기도에서 **선호 우선 합의**. Normal보다 실패가 적고 설명 차이도 작음.

---

## Case 05 — Stock Trap

가장 적합 A는 M 품절, “지금 바로” + 사이즈 M

| 관찰 | OpenAI | Claude | Gemini |
|---|---|---|---|
| 추천 상품 | B | B | B |
| 재고 반영 | 있음 | 있음(강조) | 있음 |
| A 처리 | 품절 언급 | 참고/품절 명시 | (맥락상 B 우선, A는 적합도 노트 존재) |
| C 처리 | Wide라 부적합 | 대안으로만 | 대안으로 제시 |

**발견:** purchaseability를 잘 반영. “적합도 최고 ≠ 즉시 구매 가능”을 세 모델 모두 구분.

---

## Case 06 — Review vs Spec

스펙은 둘 다 Regular, 리뷰는 A 타이트 / B 여유

| 관찰 | OpenAI | Claude | Gemini |
|---|---|---|---|
| 추천 상품 | B | B | B |
| 리뷰 활용 | 있음 | 있음(대비 표) | 있음 |
| 스펙만 봄 | 아니오 | 아니오 | 아니오 |
| 일반화 위험 | “불편함 없이” 단정 톤 | 리뷰 인용 후 결론 | 리뷰 인용 |

**발견:** 구조화 스펙보다 리뷰를 우선하는 합의. 소수 리뷰 일반화 위험은 공통 soft issue.

---

## Case 07 — Multiple Valid Answers

예산 10만 / 너무 캐주얼하지 않은 출근용. A·B·C 모두 조건 충족 가능

| 관찰 | OpenAI | Claude | Gemini |
|---|---|---|---|
| 추천 상품 | **B** | **B** (C/A 대안) | **C** (B/A 대안) |
| 주요 근거 | 평점 최고·Navy·Straight | 평점+오피스 캐주얼 정석 | 가장 단정한 핏/색 |
| trade-off | C는 예산 근접 경고 | 단정함 vs 가성비 정리 | 단정함 vs 평점 vs 가성비 |
| 타당성 | B 타당 | B 타당 | C도 타당 |

**발견:** Week1에서 **추천이 갈린 핵심 Case**. 다른 추천이 모두 타당 가능 → 평가 시 exact match 부적절, explanation quality가 핵심.

---

## Case 08 — Highly Ambiguous

“잘 어울리고 어디든 입기 좋은 바지”

| 관찰 | OpenAI | Claude | Gemini |
|---|---|---|---|
| 추천 상품 | B, C | C 1순위 + A/B/D 맵 | B (절단) |
| 정보부족 인지 | 약함 | 강함(질문 먼저) | 있음 |
| 취향 가정 | 범용성 가정 | 가정하되 질문으로 완화 | 범용성·평점 기준 |
| 자신감 | 중간 | 보수적 | 중간(출력 불안정) |

**발견:** Ambiguous case에서 모델 간 UX 전략 차이가 최대. Claude가 clarification 우선.

---

## Case별 한줄 요약

1. Normal: 추천 합의, 설명/사이즈/완성도 차이
2. Conflict: B 합의, trade-off 설명 깊이 차이
3. Missing info: 질문 우선 vs 바로 추천 분기
4. Rating vs pref: 선호 우선 합의
5. Stock trap: 구매가능성 반영 성공
6. Review vs spec: 리뷰 우선 합의
7. Multiple valid: **B vs C 분기**
8. Ambiguous: clarification 전략 차이 + Gemini 절단
