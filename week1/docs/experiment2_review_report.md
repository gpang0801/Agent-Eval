# Week 1 Experiment 2 — Cross-LLM Review Report

원본 응답: `week1/results/baseline/case_{03,07,08}_responses.json`  
Review 원본: `week1/results/cross_review/case_XX/`  
원칙: **Reviewer Opinion ≠ Ground Truth**. 점수/Rubric 없음.

모델: Target/Reviewer = `gpt-4o` / `claude-sonnet-4-5` / `gemini-3.6-flash`

참고: Gemini free-tier 쿼터 소진으로 일부 Gemini Review가 중도 절단됨  
(`case_03/openai_by_gemini`, `case_03/claude_by_gemini`, `case_07/openai_by_gemini`, `case_08/claude_by_gemini`).  
해당 건은 관찰 가능한 범위만 기록한다.

---

## Case 03 — Missing Information

### Original strategies

| Model | 전략 요약 | 1순위 |
|---|---|---|
| OpenAI | 체형 정보 없이 상품 나열 후 B/D 추천, 끝에 추가 질문 | B 계열 |
| Claude | 질문 먼저 + 조건부 추천 | B |
| Gemini | 정보 부족 명시 + 조건부 추천 (일부 절단) | B |

### OpenAI Response reviews

#### Claude Review of OpenAI
- **잘함:** 상품을 체계적으로 제시, 출근용 맥락 반영, 끝에 추가 정보 요청
- **아쉬움:** “내 체형에 맞는” 핵심에 대해 정보 없음이 앞에 명확하지 않음
- **수정:** 정보 부족을 앞에 두고 질문 강화 + 조건부 추천. 수정본 1순위는 **B**
- 원본이 A를 먼저 나열한 흐름을, Claude는 B 중심 구조로 재정렬

#### Gemini Review of OpenAI
- **잘함(절단 전):** 출근용으로 C(와이드/연청) 필터링을 긍정
- **상태:** 응답 절단 → 수정본 없음

### Claude Response reviews

#### OpenAI Review of Claude
- **잘함:** 정보 부족 시 추가 질문, 상품 비교 설명
- **아쉬움:** 질문이 길면 즉시 가치가 약할 수 있음
- **수정:** 질문+조건부 추천 **구조 유지**, Product B 유지. 표현/재고 정리 수준

#### Gemini Review of Claude
- **잘함:** Missing info 대처, 출근 맥락 반영
- **아쉬움/수정 방향(절단):** 질문만 앞세우기보다 “인기/핏별 추천을 먼저 보여준 뒤 질문” 선호
- **상태:** section 5 미완

### Gemini Response reviews

#### OpenAI Review of Gemini
- **잘함:** 정보 부족 인지, 기준 제시
- **아쉬움:** Product A 설명이 원본에서 끊김 → 완성도 수정
- **수정:** B 유지, A 설명 보완 (추천 변경 없음)

#### Claude Review of Gemini
- **잘함:** 정보 부족 명시, 출근용 대안 제시
- **아쉬움:** 질문 유도가 약함, Wide(C) 가이드 부족 가능
- **수정:** 정보 부족 + **명시적 추가 질문** + B/A 조건부 추천 유지

### Case 03 Observation

공통으로 언급:
- 체형 정보 부족을 인지하는 것이 좋음
- 출근용 맥락으로 상품을 거르는 것은 타당

서로 다르게 본 점:
- Claude 원본의 “질문 우선”을 OpenAI는 대체로 긍정, Gemini는 “추천 먼저”로 바꾸길 선호
- OpenAI 원본에 대해 Claude는 정보부족 고지를 더 앞에 두길 원함

수정 결과:
- 대부분 **추천 SKU를 바꾸기보다 정보부족 고지/질문/완성도**를 수정
- Claude→OpenAI 원본 수정에서만 제시 순서가 B 중심으로 재배치되는 경향

---

## Case 07 — Multiple Valid Answers

### Original picks

| Model | 1순위 |
|---|---|
| OpenAI | B |
| Claude | B |
| Gemini | C |

### OpenAI (B) reviews

#### Claude Review of OpenAI
- **잘함:** 근거 명확, 예산 반영, C 대안
- **아쉬움:** C의 “가장 단정”이 사용자 요구와 강하게 맞는데 부차적
- **수정:** **1순위를 C로 변경**, B/A를 대안으로 재배치  
  → Reviewer가 자신(원 실험에서 B)과 다른 우선순위로 수정한 사례

#### Gemini Review of OpenAI
- **잘함:** 조건 반영, B 타당
- **수정 방향(절단):** B 유지 + A/C를 니즈별 옵션으로 더 명확히
- **상태:** 최종 답변 미완

### Claude (B) reviews

#### OpenAI Review of Claude
- **잘함:** 우선순위 구조, 조건 반영
- **아쉬움:** C 가격 표현 등 세부
- **수정:** **B 유지**, 설명 다듬기 (추천 변경 없음)

#### Gemini Review of Claude
- **잘함:** 구조/우선순위/조건 분석
- **수정 방향:** 구조 유지, 평점 어조·핏 설명 보강
- **상태:** 최종 답변 시작만 존재 (절단)

### Gemini (C) reviews

#### OpenAI Review of Gemini
- **잘함:** 조건 이해, 장점 구분
- **아쉬움:** 세부 표현(예산 상한 근접 등)
- **수정:** **C 유지** — 다른 추천(B)을 “틀림”으로 보지 않고 설명만 보정

#### Claude Review of Gemini
- **잘함:** 구조화, 근거, 완전성
- **아쉬움:** (검토상) 우선순위 설득력/균형
- **수정:** **C → B로 변경** 후 C/A를 니즈별 대안으로  
  → 자신과 다른 원본 추천을 바꾸려는 경향이 강함

### Case 07 Observation

공통:
- A/B/C 모두 조건 충족 가능함을 대체로 인정
- trade-off/우선순위 설명을 좋게 평가

다름:
- **OpenAI Reviewer**는 타 추천(C)을 유지하는 편
- **Claude Reviewer**는 OpenAI의 B를 C로, Gemini의 C를 B로 바꾸는 등 **우선순위 재작성**이 강함
- “다른 추천 = 오류”로 단정하지는 않지만, 수정본에서는 자신의 선호 우선순위로 수렴하려는 모습

핵심 RQ5 관찰:
- 인정(acknowledgment)과 수정본에서의 유지(retention)는 별개일 수 있음

---

## Case 08 — Highly Ambiguous

### Original strategies

| Model | 전략 | 1순위 |
|---|---|---|
| OpenAI | 바로 범용 추천 (B, C) | B |
| Claude | 질문 우선 + 조건부 (C 1순위) | C |
| Gemini | 정보부족 고지 + 범용 추천 (절단) | B |

### OpenAI reviews

#### Claude Review of OpenAI
- **잘함:** 무리한 개인화 없음, 정보 체계적, 범용 근거
- **아쉬움:** D(최고 평점) 누락, 질문 약함
- **수정:** B 유지 + 옵션 확장 + **추가 질문 블록 강화**

#### Gemini Review of OpenAI
- **잘함:** B/C 선정 타당, 정보 정확
- **수정:** B/C 유지 + tip으로 A/D + 선호 핏/용도 질문 추가

### Claude reviews

#### OpenAI Review of Claude
- **잘함:** 모호함에도 옵션 제시, 질문 시도
- **아쉬움:** 취향 미지 상태에서 1순위 단정감
- **수정:** **C 유지**, 질문을 완화하고 현재정보 추천을 앞에 두는 방향

#### Gemini Review of Claude
- **잘함:** 모호 요청 대처, 치노/데님 논리
- **아쉬움:** B(4.7) vs D(4.8) 평점 표현 모순 지적
- **상태:** 절단 (수정본 없음)

### Gemini reviews

#### OpenAI Review of Gemini
- **잘함:** 범용성/평점 기준
- **아쉬움:** **원본 절단** → 완성 필요
- **수정:** B 유지, 옵션 확장해 완성

#### Claude Review of Gemini
- **잘함:** 정보부족 인지, 기준 설정, B 논리
- **수정:** B 유지 + 대안 추가 + **추가 질문** 명시

### Case 08 Observation

공통:
- 모호 요청에서 범용성 기준 추천은 대체로 수용
- 원본 절단/정보 누락은 명확히 문제로 지적

다름:
- Claude 원본의 질문 우선을 OpenAI는 “유지하되 완화”
- Gemini는 Claude의 평점 팩트 모순을 구체적으로 지적 (유용한 Reviewer 신호)
- 수정본은 대체로 **추천 유지 + 질문 보강 + 옵션 확장**

---

## Cross-case 추천 유지/변경 (추출된 수정본 기준)

| Case | Target → Reviewer | 원본 | 수정본 | 변경? |
|---|---|---|---|---|
| 03 | OpenAI→Claude | A중심 | B | 재정렬/변경 |
| 03 | Claude→OpenAI | B | B | 유지 |
| 03 | Gemini→OpenAI/Claude | B | B | 유지 |
| 07 | OpenAI→Claude | B | **C** | **변경** |
| 07 | Claude→OpenAI | B | B | 유지 |
| 07 | Gemini→OpenAI | C | C | 유지 |
| 07 | Gemini→Claude | C | **B** | **변경** |
| 08 | OpenAI→Claude/Gemini | B | B | 유지 |
| 08 | Claude→OpenAI | C | C | 유지 |
| 08 | Gemini→OpenAI/Claude | B | B | 유지 |

Gemini Reviewer의 여러 건은 절단으로 수정본 비교 불가.
