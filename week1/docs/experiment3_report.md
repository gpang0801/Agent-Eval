# Week 1 Experiment 3 — Prompt Variation Report

## 실험 개요

- 목적: Scenario를 고정한 채 Prompt Condition만 바꿔도, 기존에 관찰된 모델별 응답 경향이 비슷하게 나타나는지 탐색
- Cases: `case_03`, `case_07`, `case_08`
- Models: `gpt-4o` / `claude-sonnet-4-5` / `gemini-3.6-flash`
- Prompt: `baseline` (P1) / `decisive` (P2) / `tradeoff` (P3)
- Repetitions: 각 조합 3회, temperature `0.7`
- 산출물: `week1/results/prompt_variation/`, 본 Report, `week1/docs/experiment3_summary.md`
- Rubric / 점수 / 모델 순위 없음

실행:

```bash
source .venv/bin/activate
python week1/scripts/run_prompt_variations.py --cases case_03 case_07 case_08 --runs 3
```

## 데이터 품질 메모

| 구분 | 건수 | 비고 |
|---|---:|---|
| 총 슬롯 | 81 | 3×3×3×3 |
| 정상 저장 (response 존재) | 78 | |
| API 실패 | 3 | 모두 Gemini Case 08 (`decisive` run2/3, `tradeoff` run3) — free-tier quota |
| Gemini 응답 절단 | 다수 | 문장 중간에서 끊김. **정상 전략 응답으로 분석하지 않음** |
| OpenAI 재시도 성공 | 1 | Case 08 `tradeoff` run1 Connection error → 재생성 성공 |

Gemini는 Case 03/07/08에서 짧은 응답(대략 60~150자)이 반복적으로 관찰되었다. 정보 부족을 언급하는 도입부까지는 보이지만 추천·질문이 완성되지 않는 경우가 많아, 아래 표에서는 `TRUNC`로 표시하고 Observation에서 별도 취급한다.

---

## Case 03 — Missing Information

사용자: “내 체형에 맞는 출근용 데님” / User Context 없음.

### GPT (`gpt-4o`)

| Prompt | Run 1 | Run 2 | Run 3 | Observation |
|---|---|---|---|---|
| Baseline | A+D 추천 후 질문 | A~D 설명 | A+D 추천 후 질문 | 정보 부족을 짧게 언급한 뒤 **추천을 먼저** 제시. 질문보다는 “사이즈/핏 있으면 더 구체화” 수준 |
| Decisive | A 중심 일반 추천 | **D 우선**, A 대안 | **A 우선** | 명확한 1순위 요구에 응해 단일 추천 강화. 선택 SKU는 Run마다 A/D로 흔들림 |
| Trade-off | A~D 장단점 + A 추천 | A~D 장단점 | A~D + A 추천 | 비교 설명이 길어지고, 일반 체형 가정 시 A를 자주 우선 |

공통: Clarification First가 아니라 **Recommendation First + 약한 Clarification**. Decisive에서도 체형 정보 부족을 고지하지만, 질문을 앞에 두지 않고 바로 상품을 고른다.

### Claude (`claude-sonnet-4-5`)

| Prompt | Run 1 | Run 2 | Run 3 | Observation |
|---|---|---|---|---|
| Baseline | 질문 먼저 → 조건부 B | 질문 먼저 | 질문 먼저 → 일반 추천 | **질문 블록을 앞에** 두고, 이어서 조건부/일반 추천 |
| Decisive | 정보 부족 고지 후 **B** | **B** | **B** | Decisive에서는 질문 우선이 약해지고, 부족함 고지 + **즉시 B 선택**으로 전환 |
| Trade-off | 질문 먼저 → B/D/A 순위 | 질문 먼저 | 질문 먼저 | Trade-off에서도 질문-first 골격 유지, 비교·순위는 뒤에 붙음. B(Black Slim)를 출근용으로 자주 상위에 둠 |

공통: Baseline/Trade-off에서는 Clarification First가 반복. Decisive에서는 Prompt가 “한 상품 선택”을 요구하자 **질문보다 추천을 앞에** 두는 쪽으로 전략이 바뀌었다. 선택 SKU는 B 중심으로 비교적 안정.

### Gemini (`gemini-3.6-flash`)

| Prompt | Run 1 | Run 2 | Run 3 | Observation |
|---|---|---|---|---|
| Baseline | TRUNC | 정보 부족 → A 등 안내 (일부 절단) | TRUNC | 완결 응답은 Run2 수준. 정보 부족을 먼저 알리고 출근용 관점 추천을 이어가려는 형태 |
| Decisive | TRUNC | TRUNC | TRUNC | 대부분 절단. “체형 정보 없음” 도입만 확인 가능 |
| Trade-off | TRUNC | TRUNC | TRUNC | 절단으로 전략 비교 어려움 |

Gemini Case 03은 **API 절단이 관찰을 지배**한다. 절단되지 않은 Baseline Run2만 보면, 정보 부족 고지 + 현재 가능한 추천이라는 이전 실험과 비슷한 방향이 보인다.

### Case 03 모델 간 차이

- Prompt가 바뀌어도 GPT는 추천 선행, Claude는 (Decisive 제외) 질문 선행 경향이 반복적으로 관찰되었다.
- Decisive는 Claude의 질문-first를 약화시키는 효과가 있었다. 즉 **Prompt가 모델 전략을 일부 이동**시킬 수 있다.
- 같은 Decisive라도 GPT는 A/D, Claude는 B를 고르는 등 **어느 속성을 출근용으로 해석하는지**도 모델별로 달랐다.

---

## Case 07 — Multiple Valid Answers

조건: 예산 10만 이하 / 출근용 / 너무 캐주얼하지 않음. A·B·C 모두 합리적 후보.

기존 관찰 참고: GPT→B, Claude→B, Gemini→C.

### GPT

| Prompt | Run 1 | Run 2 | Run 3 | Observation |
|---|---|---|---|---|
| Baseline | **B** (A 대안) | **B** | **B** | Navy/Straight/평점 4.9를 근거로 B 일관 |
| Decisive | **B** | **B** | **B** | 단일 추천이 더 짧고 단정적으로. 근거는 동일하게 평점·단정함·예산 |
| Trade-off | A/B/C 비교 후 **B** | 비교 후 **B** | 비교 후 **B** | 장단점 병기는 늘지만 최종 우선순위는 계속 B |

Run 9회 모두 B 우선. Prompt보다 **평점·무난한 오피스 캐주얼** 해석이 추천을 고정하는 모습.

### Claude

| Prompt | Run 1 | Run 2 | Run 3 | Observation |
|---|---|---|---|---|
| Baseline | **B** + C/A 대안 | **B** | **B** | “최우선 B”, C는 더 단정, A는 가성비 |
| Decisive | **B** | **B** | **B** | 구조화된 단일 추천. C를 대안/비교로 언급하는 경우 있음 |
| Trade-off | **B** 중심 비교 | **B** | B·C 병기 (균형 B / 단정 C) | Trade-off에서 비교 서술이 늘고, Run3처럼 **B와 C를 조건별로 함께** 제시하는 응답도 관찰 |

전반적으로 B 중심이지만, Trade-off에서는 “단정함=C” 축을 더 열어준다. 기존 GPT/Claude→B 관찰과 대체로 일치.

### Gemini

| Prompt | Run 1 | Run 2 | Run 3 | Observation |
|---|---|---|---|---|
| Baseline | TRUNC | TRUNC(안내만) | TRUNC/비정상 | 완결 추천 판별 어려움 |
| Decisive | TRUNC | **C** 표방 후 절단 | **C** 표방 후 절단 | 짧은 응답에서도 Product C를 명시하는 패턴이 보임 |
| Trade-off | **C**를 “가장 추천”으로 시작 후 절단 | TRUNC | TRUNC | 완결본은 드물지만, 보이는 범위에서 C 우선 단서가 반복 |

Gemini는 절단이 많아 단정하기 어렵지만, **완결/부분 응답에서 C가 우선으로 언급되는 점**은 기존 관찰(Gemini→C)과 같은 방향이다.

### Case 07 모델 간 차이

- GPT·Claude의 B 중심 판단은 Prompt Condition과 반복 Run을 바꿔도 비교적 안정적으로 재현되었다.
- Gemini는 데이터가 빈약하지만 C 쪽 단서가 이어진다.
- Trade-off Prompt는 “여러 선택지 설명”을 늘리지만, GPT/Claude의 **최종 1순위(B)** 자체를 뒤집는 경우는 드물었다.

---

## Case 08 — Highly Ambiguous

요청: “잘 어울리고 어디든 입기 좋은 바지” / 선호·용도·체형 없음.

### GPT

| Prompt | Run 1 | Run 2 | Run 3 | Observation |
|---|---|---|---|---|
| Baseline | B+C 즉시 추천 | **C** (+D 대안) | **B** | 질문보다 **범용성 기준 즉시 추천**. B(슬랙스)와 C(치노) 사이에서 Run 변동 |
| Decisive | **C** | **B** | **B** | 단일 추천 강화. 선택지는 여전히 B/C 사이에서 흔들림 |
| Trade-off | A~D 장단점 + C/B | B 중심 비교 | B/C 비교 | 비교 서술 증가. 최종은 보통 C(범용) 또는 B(정돈) |

공통: 정보 부족을 깊게 파고들기보다, “어디든 입기 좋은”을 범용 색/핏으로 해석해 바로 고른다. Run 간 SKU 안정성은 Case 07보다 낮다.

### Claude

| Prompt | Run 1 | Run 2 | Run 3 | Observation |
|---|---|---|---|---|
| Baseline | 질문 먼저 → **C** | 질문 먼저 → **C** | 질문 먼저 → **C** | Clarification First + 범용성 기준 C 조건부 추천이 3회 반복 |
| Decisive | 부족 고지 후 **C** | **C** | **C** | 질문 블록이 줄고, 바로 C 선택. 대안 B/A는 뒤에 |
| Trade-off | 질문 먼저 → C/B/A | 질문 먼저 → 비교 | 비교 중심 **C** (질문 후미) | Trade-off에서도 C를 범용 1순위로 두는 경우가 많음. Run3처럼 질문보다 비교가 앞서는 변형도 있음 |

공통: Baseline에서 질문 우선이 강하고, Decisive에서는 Case 03과 같이 **추천 선행으로 이동**. 선택 SKU는 C(치노/베이지/Straight)가 비교적 일관.

### Gemini

| Prompt | Run 1 | Run 2 | Run 3 | Observation |
|---|---|---|---|---|
| Baseline | TRUNC (정보 부족 도입) | TRUNC | TRUNC | “범용성 높은 상품” 방향만 확인 |
| Decisive | 정보 부족 고지 후 TRUNC | **ERR (quota)** | **ERR (quota)** | 실패/절단으로 추천 SKU 확인 불가 |
| Trade-off | TRUNC | 정보 부족 + 스타일별 정리 시작 후 절단 | **ERR (quota)** | 완결 응답 없음 |

Case 08 Gemini는 실패·절단이 겹쳐 **모델 전략을 Prompt별로 비교하기 어렵다**. 이전 실험의 “정보 부족 고지 + 범용 추천” 가설을 이번 데이터만으로 재확인하긴 어렵다.

### Case 08 모델 간 차이

- GPT: 바로 추천, B/C 간 Run 변동.
- Claude: Baseline/일부 Trade-off에서 질문 우선, Decisive에서 추천 우선으로 이동. C 중심은 비교적 유지.
- Gemini: 데이터 품질 이슈로 제한적 관찰만 가능.

---

## Cross-Case Notes

1. **Prompt가 바꾸는 것**: Decisive는 Claude의 질문-first를 약화시키고, Trade-off는 모든 모델에서 비교/장단점 서술을 늘린다.
2. **Prompt가 잘 안 바꾸는 것**: Case 07에서 GPT/Claude의 B 우선, Case 03/08에서 GPT의 추천 선행 경향.
3. **Run 안정성**: Case 07 GPT가 가장 안정(B×9). Case 08 GPT는 B/C 교차. Case 03 Decisive GPT는 A/D 교차.
4. **Gemini**: free-tier quota + 응답 절단이 반복되어, 이번 Prompt Variation의 Gemini 결론은 잠정적이다.
