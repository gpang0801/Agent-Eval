# Week 1 Experiment 3 — Prompt Variation Summary

## 한 줄 요약

같은 Shopping Scenario에서 Prompt 응답 방식만 바꿔도, **일부 모델 경향(예: Case 07의 B 중심, GPT의 추천 선행)은 반복**되고, **일부 전략(예: Claude의 질문 우선)은 Decisive Prompt에 의해 이동**하는 모습이 관찰되었다. Gemini는 quota/절단으로 결론이 제한적이다.

## 실험 범위

- Cases: 03 / 07 / 08
- Prompt: baseline / decisive / tradeoff
- Models: GPT-4o / Claude Sonnet 4.5 / Gemini 3.6 Flash
- 81 슬롯 중 78 응답 저장, Gemini API 실패 3건, Gemini 절단 다수
- 상세 표: `week1/docs/experiment3_report.md`
- Raw: `week1/results/prompt_variation/`

```bash
source .venv/bin/activate
python week1/scripts/run_prompt_variations.py --cases case_03 case_07 case_08 --runs 3
```

---

### Q1. 같은 모델에서 Prompt가 바뀌어도 기존 경향이 유지되는가?

**부분적으로 예.**

- **유지에 가까운 예**
  - Case 07 GPT: baseline/decisive/tradeoff 모두 **B 우선**이 반복.
  - Case 07 Claude: 대체로 **B 우선** (Trade-off에서 C를 조건별 대안으로 더 열어줌).
  - Case 03/08 GPT: Prompt와 무관하게 **추천을 먼저** 제시하는 패턴이 반복.
- **이동이 보인 예**
  - Case 03/08 Claude: Baseline(및 많은 Trade-off)에서는 **질문 먼저**, Decisive에서는 **정보 부족 고지 + 즉시 추천**으로 전환.

즉 “모델 경향이 Prompt에 완전히 불변”은 아니고, **판단 축(어떤 상품을 고를지)** 과 **응답 순서(질문 vs 추천)** 가 Prompt에 다르게 반응했다.

---

### Q2. Prompt 변화가 모델 간 차이보다 크게 작용하는 경우가 있는가?

**가끔 있다. 특히 Claude × Decisive.**

- Decisive는 Claude의 Clarification-first를 약화시켜, 표면상 GPT와 더 비슷하게 “한 상품을 고르는” 형태로 만든다.
- 다만 고른 상품과 근거는 여전히 다를 수 있다 (Case 03 Decisive: GPT는 A/D, Claude는 B).
- Trade-off는 모든 모델에서 비교 서술을 늘리지만, Case 07처럼 **최종 1순위를 뒤집는 힘은 제한적**이었다.

---

### Q3. Prompt가 달라도 모델별 차이가 반복되는 Case가 있는가?

**있다. 특히 Case 07, 그리고 Case 03의 응답 순서.**

- Case 07: GPT/Claude → B 중심, Gemini → (부분 응답 기준) C 단서가 이어짐. 기존 실험 방향과 유사.
- Case 03: GPT 추천 선행 vs Claude 질문 선행(Baseline/Trade-off)이 Prompt를 바꿔도 자주 대비됨.
- Case 08: GPT는 바로 추천·SKU 변동, Claude는 Baseline에서 질문+ C 조건부 추천이 반복. Gemini는 데이터 부족.

---

### Q4. 동일 Model + Prompt에서도 Run마다 판단이 달라지는가?

**Case에 따라 다르다.**

- **안정**: Case 07 GPT (B×9), Case 07 Claude baseline/decisive (B), Case 08 Claude baseline (질문→C).
- **불안정**: Case 08 GPT (B/C 교차), Case 03 Decisive GPT (A/D 교차), Case 07 Claude tradeoff Run3 (B·C 조건별 병기).
- 따라서 한 번의 생성 결과를 모델의 고정 경향으로 읽기 어렵고, 반복 관찰이 필요하다는 당초 가정이 지지된다.

---

### Q5. 어떤 Case에서 모델/Prompt 차이가 가장 크게 나타나는가?

**관찰상 Case 03과 Case 08이 “전략(질문 vs 추천)” 차이가 크고, Case 07은 “선택 SKU” 차이가 뚜렷하다.**

| Case | 두드러진 축 |
|---|---|
| 03 Missing Info | 질문-first vs 추천-first; Decisive가 Claude 전략을 이동 |
| 07 Multiple Valid | B vs C 선택축; Prompt보다 모델/우선순위 해석 차이가 더 안정적으로 재현 |
| 08 Ambiguous | GPT의 즉시 추천·SKU 흔들림 vs Claude의 질문+범용 C; Gemini는 실패/절단으로 비교 제한 |

이번 범위에서는 **Case 07이 “Prompt를 바꿔도 모델 간 추천 차이가 남는가”** 질문에 가장 깨끗한 신호를 주었고, **Case 03이 “Prompt가 응답 전략을 바꾸는가”** 질문에 가장 분명한 신호를 주었다.

---

## Interpretation 제한

- Gemini free-tier quota 및 응답 절단이 많아 Gemini 관련 일반화는 하지 않는다.
- “Claude는 원래 질문을 먼저 한다”가 아니라, **해당 Case·Prompt·반복에서 질문 우선이 자주 관찰**된 것으로 읽는다.
- Prompt 优劣 비교, 점수화, 모델 순위는 이번 단계의 목적이 아니다.

## 다음으로 열어둘 질문

- Gemini를 유료/다른 모델로 재실행하면 Case 07의 C 경향이 완결 응답에서도 유지되는가?
- Decisive가 Claude의 질문 전략을 약화시키는 현상이 다른 Missing-info Case에서도 재현되는가?
- Case 08처럼 모호한 요청에서 GPT의 B/C 교차는 temperature 외 요인(프롬프트 미세 차이)에도 민감한가?
