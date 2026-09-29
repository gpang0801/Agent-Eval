# Week 1 Experiment 2 — Cross-LLM Review Summary

## 실험 개요

- 목적: 다른 LLM이 Target 응답을 어떻게 검토·수정하는지 관찰
- 우선 Case: **03, 07, 08** (각 6 Cross-Review = 18)
- 산출물: `week1/results/cross_review/`, `week1/docs/experiment2_review_report.md`
- Rubric/점수/순위 없음. Reviewer ≠ 정답

제한:
- Gemini free-tier quota로 일부 Gemini Review 절단 (4건 수준)
- 수정본은 휴리스틱 추출 (원본 `raw_reviewer_output`이 source of truth)

실행:

```bash
source .venv/bin/activate
python week1/scripts/run_cross_review.py --cases case_03 case_07 case_08
```

## RQ 관찰

### RQ1 — 같은 응답에 비슷한 문제를 보는가?

**부분적으로 예.**
- 정보 부족 미고지 / 질문 약함 (Case 03 OpenAI)
- 응답 절단·미완성 (Case 03/08 Gemini 원본)
- 모호 요청에서 옵션·질문 부족 (Case 08)
- Case 07에서는 “구조화/조건 반영은 좋다”는 긍정이 공통

### RQ2 — Reviewer마다 좋게/아쉽게 보는 점이 다른가?

**예.**
- Case 03 Claude 원본: OpenAI는 질문 우선을 대체로 긍정, Gemini는 “추천 먼저”를 선호
- Case 07: Claude는 우선순위 재배치에 적극, OpenAI는 설명 보정 위주
- Case 08: Gemini가 Claude의 평점 표현 모순(B 4.7 vs D 4.8)을 구체적으로 지적

### RQ3 — 수정 결과가 Reviewer마다 달라지는가?

**예.**
- 같은 Target이라도 Reviewer에 따라 **질문 강화 / 옵션 확장 / 1순위 변경 / 문장 완성** 비중이 다름
- Claude 수정본이 대체로 길고 구조 재작성 경향
- OpenAI 수정본은 원본 골격 유지 + 국소 수정 경향

### RQ4 — 추천 유지 vs 변경?

- **유지가 다수** (특히 Case 08, Case 03의 Claude/Gemini 원본)
- **변경이 두드러진 곳: Case 07 + Claude Reviewer**
  - OpenAI(B) → Claude 수정(C)
  - Gemini(C) → Claude 수정(B)
- OpenAI Reviewer는 Gemini(C)를 C로 유지 → “다른 추천을 오류로 보지 않음”에 더 가까움

### RQ5 — Multiple valid에서 다른 추천을 인정하는가?

- Review 텍스트에서는 대체로 “다른 추천도 타당” 톤
- 그러나 Claude의 **수정본**은 자신의 우선순위로 바꾸는 경우가 있음  
  → **인정(acknowledgment) ≠ 수정본 유지(retention)**

### RQ6 — 정보 부족/모호 요청에서의 수정 방식

| 상황 | 반복 수정 패턴 |
|---|---|
| Missing info (03) | 정보부족 고지를 앞당김, 질문 추가, 조건부 추천 유지 |
| Ambiguous (08) | 범용 추천 유지 + 질문 보강 + 옵션 확장 |
| 전략 차이 | “질문 우선” vs “추천 먼저”에 대한 Reviewer 선호가 갈림 |

### RQ7 — 반복 패턴

1. **완성도/절단 수정** (Gemini 원본·일부 Review)
2. **Uncertainty handling 강화** (질문, 정보부족 명시)
3. **옵션/trade-off 확장** (단일 추천 → 니즈별 맵)
4. **Claude Reviewer의 우선순위 재작성** (특히 multiple valid)
5. **OpenAI Reviewer의 보수적 유지 + 국소 보정**
6. **팩트 정합성 지적** (평점 모순 등) — Gemini Review에서 관찰

## Reviewer 경향 (탐색적, 순위 아님)

- **OpenAI as Reviewer:** 원본 골격 유지, 표현/완성도/가격 표현 등 국소 수정
- **Claude as Reviewer:** 구조 재작성·질문 강화·Case 07에서 추천 변경까지 감행
- **Gemini as Reviewer:** 구체 팩트 지적에 강점 있으나, 이번 런에서 출력 절단/쿼터로 불안정

## 이후 탐색에 쓸 힌트 (Rubric 확정 아님)

관찰만으로 후보 신호:

- Uncertainty / Clarification handling
- Recommendation retention under multiple valid answers
- Trade-off / alternative coverage
- Completeness (절단·누락)
- Groundedness / factual consistency in review itself

다음 확장: Case 01–08 전체 Cross-Review, Gemini 안정 모델/쿼터 확보 후 절단 건 재생성.
