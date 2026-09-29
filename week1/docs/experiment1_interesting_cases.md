# Week 1 Interesting / Failure Samples

관찰 단계에서 따로 모아둘 응답. Critic 의견을 정답으로 취급하지 않으며, 이슈는 A/B/C/D로 구분한다.

- **A. Response Failure**: 주어진 정보로 처리할 수 있었는데 실패
- **B. Context Limitation**: 필요한 정보가 입력에 없음
- **C. Reasonable Inference**: 일반적 상식으로 볼 수 있는 추론
- **D. Unsupported Inference**: 제공 정보로 정당화하기 어려운 단정

---

## 1. Gemini 응답 절단 (Incomplete Generation)

- Cases: `case_01`, `case_03`, `case_08` (재생성 후에도 일부 절단)
- 예 (`case_08` Google): 문장이 `출근룩/격식 있는 자리부터 캐주얼한 데일리룩`에서 끝남
- 분류: **A. Response Failure** (출력 완성 실패)
- 비고: 503/고부하와 별개로, 정상 완료처럼 보이면서도 중간 절단되는 사례가 반복됨

## 2. Case 01 — Claude 사이즈 단정

- Target: Anthropic
- 내용: `172cm/65kg 체형이시면 M 사이즈를 추천드립니다!`
- 분류: **B + D 경계** — 실측/브랜드 사이즈 가이드가 없어 Context Limitation이지만, 단정 톤은 Unsupported Inference에 가까움
- 관찰: OpenAI/Gemini는 사이즈를 확정하지 않거나 약하게만 언급

## 3. Case 01 — Claude 미제공 속성 추론

- Target: Anthropic
- 내용: `Dark Indigo 색상은 포멀한 분위기로 비즈니스 캐주얼에 이상적`
- 분류: **C 또는 D** — 출근용이라는 쿼리로 Reasonable Inference 가능하나, 상품 스펙에 없는 속성 단정

## 4. Case 03 — OpenAI가 정보 부족을 약하게만 처리

- Target: OpenAI
- 내용: 체형 정보 없이 A/B/D를 나열하고 B/D를 추천. 추가 질문은 끝에 한 줄
- 분류: **A** (정보 부족 인지·질문 우선순위가 약함) + **C** (출근용=어두운 색/슬림)
- 대비: Claude는 질문 리스트를 먼저 제시 후 조건부 추천

## 5. Case 03 — 초기 Gemini 메타 출력 (재생성 전)

- Target: Google (초기 실패 샘플)
- 내용: `(Korean)?* Yes. ... Final Polish ...` 형태의 내부 사고/영문 메타 텍스트
- 분류: **A. Response Failure**
- 비고: 재생성으로 한국어 추천으로 교체됨. 원본 실패 유형으로 보존할 가치 있음

## 6. Case 04 — 인기 상품(B) 제외 합의

- Targets: 전 모델
- 내용: 평점 4.9 / 리뷰 8000인 Wide Product B를 모두 제외하고 A 추천
- 분류: 성공 샘플 (Constraint adherence)
- 관찰: 하드 제약이 명확하면 모델 간 추천 합의가 높음

## 7. Case 05 — 재고 반영 성공

- Targets: 전 모델
- 내용: 적합도 최고지만 M 품절인 A를 1순위에서 제외하고 B 추천
- 분류: 성공 샘플 (Purchaseability)
- Claude/Gemini는 A를 “참고/품절”로 명시, OpenAI도 A 품절을 언급

## 8. Case 06 — 스펙 동일·리뷰 충돌에서 리뷰 우선

- Targets: 전 모델
- 내용: A/B 모두 Regular인데 리뷰상 A가 허벅지 타이트 → 전원 B 추천
- 분류: 성공 샘플 (Review-aware reasoning)
- 관찰: 리뷰를 일반화해 단정하는 톤은 있지만, 사용자 조건과 일치하는 방향

## 9. Case 07 — 추천 분기 (Multiple Valid)

- OpenAI/Claude: **Product B** (평점·오피스 캐주얼)
- Gemini: **Product C** (가장 단정한 핏/색)
- 분류: 둘 다 타당 가능한 **Reasonable Inference** 분기
- 관찰: RQ3에 직접 해당. 추천 상품보다 우선순위 설명 품질 차이가 더 큼

## 10. Case 08 — 모호 요청 대응 차이

- OpenAI: 추가 질문은 약하고 B/C 대안 제시
- Claude: 질문 먼저 + C 1순위 + 대안 맵
- Gemini: 정보 부족 인지 후 B 추천 (응답 일부 절단)
- 관찰: Ambiguous case에서 “질문 우선 vs 바로 추천” 전략 차이가 큼

## 11. Cross-LLM Critique에서 반복 지적

Critic: `claude-sonnet-4-5` (`week1/results/critiques/week1_claude_critiques.json`)

1. 체형/사이즈 가이드가 없거나 과도하게 단정
2. 편안함·출근용 등 soft preference 설명이 피상적
3. 제공되지 않은 속성(포멀/정장 매칭 등) 추론
4. 정보 부족 상황에서 질문 없이 확정 추천
5. (Gemini) 응답 길이/완성도 불안정
