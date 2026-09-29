# Week 1 — Exploratory Experiments

Week 1은 공식 evaluation rubric이나 quality dimension을 정의하기 전,
Shopping Assistant LLM 응답에서 **어떤 차이가 어떤 상황에서 나타나는지**를
탐색하는 단계입니다.

이 폴더(`week1/`) 안에 1주차 **data / scripts / results / docs**를 모아 두었습니다.

```text
week1/
├── data/scenarios/week1_scenarios.json
├── scripts/          # run_week1 / run_cross_review / run_prompt_variations / run_case01
├── results/
│   ├── baseline/
│   ├── critiques/
│   ├── cross_review/
│   └── prompt_variation/
└── docs/             # 이 문서들
```

시나리오: [`../data/scenarios/week1_scenarios.json`](../data/scenarios/week1_scenarios.json)

---

## 실험 흐름

### Experiment 1 — Multi-LLM Response Comparison

동일 Shopping Scenario를 GPT / Claude / Gemini에 입력해 응답 차이를 관찰했습니다.
(Case 01–08)

**관찰**  
명확한 선호가 있는 Case에서는 모델 간 추천이 대체로 유사했습니다.
반면 Missing Information / Multiple Valid Answers / Highly Ambiguous Case에서는
추천 상품뿐 아니라 **질문 우선 vs 추천 우선** 같은 응답 전략 차이가 드러났습니다.

↓

**Question**  
다른 LLM에게 응답을 검토·수정하게 하면, 더 나은 응답을 판별할 수 있는가?

↓

### Experiment 2 — Cross-LLM Review

우선 Case 03 / 07 / 08에서 한 모델의 응답을 다른 모델이 critique / revise 하도록 했습니다.

**관찰**  
Reviewer LLM도 항상 같은 수정 방향을 보이지 않았습니다.
같은 Target 응답에 대해 Reviewer마다 질문 강화, 1순위 변경, 국소 수정 등
다른 판단이 나타났고, **특정 Reviewer의 판단을 ground truth로 쓰기 어렵다**는
탐색적 신호가 있었습니다.

↓

**Question**  
앞서 본 차이가 특정 모델의 경향인가, 아니면 Prompt 조건에 의해 생긴 차이인가?

↓

### Experiment 3 — Prompt Variation

동일 Case 03 / 07 / 08에서 Prompt만 baseline / decisive / tradeoff로 바꾸고,
각 조합을 3회 반복 생성했습니다.

**관찰**  
일부 판단(예: Case 07에서 GPT·Claude의 B 중심 추천)은 Prompt가 바뀌어도 유지되는 편이었고,
일부 응답 전략(예: Claude의 질문 우선)과 추천 결과는 Prompt 또는 반복 생성에 따라 변했습니다.

↓

## Week 1 Conclusion

특정 LLM의 단일 응답이나 Reviewer LLM의 판단을
하나의 정답으로 사용하는 방식에는 한계가 있음을 탐색적으로 확인했습니다.

아직 공식적인 evaluation rubric이나 quality dimension을 정의한 단계는 아닙니다.

## Next

Week 2에서 Context 유무·종류에 따른 응답 차이와 Human Critique를 기록했다.
→ **[../../week2/docs/README.md](../../week2/docs/README.md)**

---

## 실행 (repo root에서)

```bash
source .venv/bin/activate
python week1/scripts/run_week1.py
python week1/scripts/run_cross_review.py --cases case_03 case_07 case_08
python week1/scripts/run_prompt_variations.py --cases case_03 case_07 case_08 --runs 3
```

## 문서 안내

| 구분 | 문서 |
|---|---|
| Exp 1 설계 | [experiment1_multi_llm.md](./experiment1_multi_llm.md) |
| Exp 1 요약 | [experiment1_summary.md](./experiment1_summary.md) |
| Exp 1 Case별 관찰 | [experiment1_case_reports.md](./experiment1_case_reports.md) |
| Exp 1 Interesting Cases | [experiment1_interesting_cases.md](./experiment1_interesting_cases.md) |
| Exp 2 설계 | [experiment2_cross_review.md](./experiment2_cross_review.md) |
| Exp 2 요약 | [experiment2_summary.md](./experiment2_summary.md) |
| Exp 2 Review 상세 | [experiment2_review_report.md](./experiment2_review_report.md) |
| Exp 3 설계 | [experiment3_prompt_variation.md](./experiment3_prompt_variation.md) |
| Exp 3 요약 | [experiment3_summary.md](./experiment3_summary.md) |
| Exp 3 상세 | [experiment3_report.md](./experiment3_report.md) |

## 결과 위치

| 실험 | 경로 | 실행 스크립트 |
|---|---|---|
| Exp 1 baseline 응답 | `week1/results/baseline/` | `week1/scripts/run_week1.py` |
| Exp 1 Claude critique | `week1/results/critiques/` | `week1/scripts/run_week1.py` |
| Exp 2 Cross-LLM Review | `week1/results/cross_review/` | `week1/scripts/run_cross_review.py` |
| Exp 3 Prompt Variation | `week1/results/prompt_variation/` | `week1/scripts/run_prompt_variations.py` |
