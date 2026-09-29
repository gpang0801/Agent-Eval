# Week 2 — Context Variation

Week 2는 Week 1에서 확인한 **Model / Prompt / Run 변화**에 더해,
**Context 유무와 종류**가 Shopping Assistant 응답을 어떻게 바꾸는지 탐색하는 단계입니다.

목적은 “Context가 있으면 항상 좋아진다”를 증명하는 것이 아닙니다.

> Context가 존재하는 AI Shopping Assistant를 평가할 때,
> Context가 없을 때와 비교하여 어떤 품질 문제와 실패 유형을 추가로 봐야 하는가?

이 폴더(`week2/`) 안에 2주차 **data / results / docs**를 모아 두었습니다.

```text
week2/
├── data/scenarios/week2_context_scenarios.json
├── results/context_variation/
└── docs/
```

시나리오: [`../data/scenarios/week2_context_scenarios.json`](../data/scenarios/week2_context_scenarios.json)  
결과: `week2/results/context_variation/`  
실험 설계: [experiment_design.md](./experiment_design.md)  
상세: [context_experiment_report.md](./context_experiment_report.md)  
Week 1: [`../../week1/docs/README.md`](../../week1/docs/README.md)

---

## 실험 설정

| 항목 | 값 |
|---|---|
| Model | `gpt-4o` (고정) |
| System Prompt | Week 1과 동일 |
| Product Data | Week 1 `case_03` / `case_06` 재사용. Case 03만 예산 초과 관찰용 Product E 추가 |
| Temperature | 0.7 |
| Max tokens | 1024 |
| 변경 변수 | Context만 (C0 / C1 / C2 / C3) |
| 생성 수 | 8 Case × 해당 조건 2개 = 16 responses (실패 없음) |

---

## 실험 흐름

### Week 1에서 남은 질문

단일 응답이나 Reviewer 판단을 정답으로 쓰기 어렵다면,
실제 서비스에서 흔히 붙는 **사용자 Context**는 평가에 어떤 축을 더하는가?

↓

### Week 2 — Context Variation

같은 Query / Product / Model / Prompt에서 Context만 바꿨습니다.

| Case | 비교 |
|---|---|
| 01 Missing User Information | C0 vs C1 |
| 02 Explicit Preference | C0 vs C1 |
| 03 Budget Context | C0 vs C1 |
| 04 Comfort Context | C0 vs C1 |
| 05 Irrelevant Context | C0 vs C2 |
| 06 Conflicting Context | C0 vs C3 |
| 07 Multiple Constraints | C0 vs C1 |
| 08 Context vs Current Intent | C0 vs C3 |

**관찰 (요약)**  
Relevant Context는 추천 근거와 제외 이유에 자주 반영되었습니다.
다만 Context가 상품 선택 자체를 바꾸는 경우와, 설명만 바꾸는 경우가 갈렸습니다.
Irrelevant Context는 이번 1회 생성에서 추천 이유를 흔들지 않았습니다.
충돌 Context에서는 현재 요청을 우선하는 응답이 관찰되었습니다.
동시에 **없는 사이즈를 체형에서 추정**하는 등, Context가 생긴 뒤에야 보이는 실패도 있었습니다.

↓

## Week 2 Conclusion

Context 평가는 “정보가 더 들어갔는가”가 아니라,
**제공된 Context와 현재 요청을 어떻게 연결했는지 / 무시했는지 / 잘못 해석했는지**를
봐야 한다는 탐색적 신호가 있었습니다.

아직 공식 Rubric이나 Evaluation Dimension을 확정하지 않습니다.

## Next

- 이번 Observation을 선행 연구 품질 차원과 대조
- Human Critique를 더 쌓아 평가 기준 후보 정리
- Rubric V1 초안

---

## 문서 안내

| 문서 | 내용 |
|---|---|
| [experiment_design.md](./experiment_design.md) | 실험 설계·RQ·종료 조건 |
| [context_experiment_report.md](./context_experiment_report.md) | Pair 비교, Human Critique, Observation |
