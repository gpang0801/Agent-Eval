# Agent-Eval

정답이 하나가 아닌 쇼핑 추천 AI의 답변 품질을 평가하는 시스템입니다. 아주대 자기주도프로젝트, 무신사 산학협력.

같은 질문에도 답이 달라지고, 여러 답이 맞을 수 있습니다. 정답 하나와 비교하는 테스트로는 품질을 판단할 수 없습니다.

핵심 질문은 모델이 좋은가가 아니라, **평가가 품질 차이를 잡아내는가**입니다.

## 한눈에 보기

| 질문 | 답 | 근거 |
|---|---|---|
| 기준으로 평가하는 것이 정답 하나와 비교하는 것보다 나은가 | 낫다 | 실제로 맞는 추천 41건 중 정답 하나와 같은 것은 21건이다. 판정 AI가 통과시킨 답 가운데 숨긴 정답과 비교하면 맞은 것이 33건, 맞는데도 통과한 틀린 답이 5건이다. [숨긴 정답](results/batch100/summary.md) · [골든셋 초안](results/golden_draft/summary.md) |
| 판정 AI는 사람과 충분히 맞는가 | 아직 아니다 | 새 대화 10개, 106칸 중 77칸이 일치했다. 사람이 실패로 본 17칸 중 11칸만 잡았다. [비교](results/live_judge/compare_l2-v4_gpt-4.1_1126_1055.md) |
| 한 번 실행한 결과를 믿어도 되는가 | 아니다 | 같은 질문 5회 반복에서 10개 중 8개 질문의 최종 판정이 뒤집혔다. [안정성](results/stability_x5/summary.md) |
| 두 버전을 비교할 때 평균 통과율로 충분한가 | 아니다 | 지시문을 고친 뒤 2층 통과 칸은 74/110에서 99/121로 늘었다. 그러나 1층 치명적 실패가 있는 대화는 10개 중 3개에서 11개 중 7개로 늘었고, 같은 종류 이력만 쓰기 기준은 10/10에서 8/11로 나빠졌다. [비교 보고서](results/poster_gaps/1126_2139/report.md) |

## 전체 흐름

```mermaid
flowchart LR
    A["질문과 시나리오"] --> B["쇼핑 AI가 대화"]
    B --> C["대화 기록"]
    C --> L1["1층 코드 검사"]
    C --> L2["2층 판정 AI"]
    C --> H["사람 판정"]
    L2 --> CMP{"사람과 일치?"}
    H --> CMP
    CMP -- "엇갈림" --> FIX["기준 문장 수정"]
    FIX --> L2
    CMP -- "확정" --> L3["3층 반복 실행"]
    L3 --> REP["버전 비교 보고서"]
    L3 --> GOLD["골든셋 후보"]
    GOLD --> APP["사람이 승인"]

    classDef ai fill:#e8f1fb,stroke:#7aa2d4,color:#1a1a1a
    classDef human fill:#fdecc8,stroke:#d4a24a,color:#1a1a1a
    class B,L1,L2,L3 ai
    class H,FIX,APP human
```

쇼핑 AI는 Claude Haiku 4.5, 판정 AI는 GPT-4.1입니다. 2층은 기준 문장을 하나씩 묻습니다. 골든셋은 자동으로 승인하지 않습니다. 후보 14건 중 승인된 것은 0건이고, 검토에서는 승인 권고 9건, 보류 2건, 제외 3건입니다. [후보 검토](results/poster_gaps/1126_2139/golden_review.md)

## 기준을 고친 방식

```mermaid
flowchart LR
    D1["해당 없는 대화까지 실패"] --> C1["언제 보는지가 없음"]
    C1 --> F1["상황 없으면 통과"]
    D2["사람 실패를 통과"] --> C2["조건 확인이 느슨함"]
    C2 --> F2["후보 전체를 읽은 정보로 확인"]
    D3["판정 AI 오판 7칸"] --> C3["마지막 턴과 도우미 말을 믿음"]
    C3 --> F3["대화 전체와 조회 자료로 확인"]

    classDef gap fill:#fdecc8,stroke:#d4a24a,color:#1a1a1a
    classDef fix fill:#e7f6e7,stroke:#6aaa6a,color:#1a1a1a
    class D1,D2,D3,C1,C2,C3 gap
    class F1,F2,F3 fix
```

처음 기준은 짧은 문장이었습니다. 같은 문장으로 판정 모델을 돌리니, 해당 없는 대화까지 실패가 나고 사람이 실패로 본 곳은 통과했습니다. 기록에 남은 세 경우는 이렇습니다.

- 사이즈를 실측으로 말하라는 기준은, 사이즈를 추천하지 않은 대화까지 실패로 봐 38개 중 37개가 실패였다. 기준마다 언제 보는지를 적고, 그 상황이 없으면 통과로 바꿨다. [변경 기록](cases/live/l2_criteria_v2.json)
- 사람이 조건 위반으로 본 5건을 판정 AI가 모두 통과시켰다. 조건은 후보 전체에 적용하고, 색·소재·종류는 읽은 정보로 확인하게 바꿨다. [확정 기준](cases/live/l2_criteria_v4.json)
- 판정 AI 오판 7칸은 마지막 턴만 본 것 2칸, 도우미 말을 사실로 믿은 것 3칸, 없는 내용을 지어낸 것 2칸이었다. 판정 지시에 대화 전체를 볼 것, 자료로 확인되기 전에는 도우미 말을 사실로 보지 말 것을 넣었다.

그 밖에 고친 것은 아래입니다.

- 흔들린 표현은 확인할 대상으로 고정한다. 평점 숫자를 그대로 전하면 통과, “높은 평점”처럼 평가를 붙이면 실패.
- 경계는 사례로 남긴다. 반팔을 요청했는데 피케를 추천하면 다른 종류.
- 코드로 셀 수 있는 오류, 즉 없는 상품, 틀린 숫자, 읽기 실패를 숨긴 것은 품질 문장에서 빼 1층 검사로 둔다.
- 취향, 말투, 사이즈표를 읽을 수 없는 환경의 실측 요구는 판정하지 않는다.

무신사 대화 기준의 변경 이유는 [cases/live/l2_criteria_v4.json](cases/live/l2_criteria_v4.json)에 있습니다. 합성 데이터 기준의 변경 이유는 [src/app/criteria/](src/app/criteria/) 파일 머리말입니다.

## 두 갈래 도우미

| | 합성 데이터 도우미 | 무신사 웹 도우미 |
|---|---|---|
| 추천 | 저장해 둔 상품·리뷰·구매 이력만 조회 | 무신사 검색과 상품 페이지를 읽고 하나 추천 |
| 모델 | Claude Haiku 4.5 | Claude Haiku 4.5 |
| 품질 기준 | [src/app/criteria/](src/app/criteria/) 지금 쓰는 판정은 v3.7 | [cases/live/l2_criteria_v4.json](cases/live/l2_criteria_v4.json) 11개 |
| 사람 판정 | 40건을 보고 기준을 고침 | 대화별 항목 판정 후 GPT와 비교 |
| 판정 모델 | GPT-4.1, 기준 문장마다 따로 | 같음 |

사실로 확인할 수 있는 실패는 코드가 판정합니다. 질문·근거·표현처럼 문장으로 봐야 하는 것은 사람과 판정 모델이 같은 기준으로 따로 판정합니다. 같은 질문을 여러 번 돌렸을 때 그 판정이 유지되는지가 안정성입니다. 추천 상품이 달라지는 것 자체는 실패가 아닙니다.

## 단계별 파일

| 단계 | 합성 데이터 도우미 | 무신사 웹 도우미 |
|---|---|---|
| 질문·시나리오 | [cases/batch100/](cases/batch100/) | [cases/live/scenarios_v2.json](cases/live/scenarios_v2.json) |
| 쇼핑 AI 실행 | [scripts/run_batch.py](scripts/run_batch.py) | [scripts/live_auto.py](scripts/live_auto.py) |
| 1층 코드 검사 | [src/app/services/l1.py](src/app/services/l1.py) | [src/app/live_l1.py](src/app/live_l1.py) |
| 2층 판정 AI | [scripts/judge_batch.py](scripts/judge_batch.py), [src/app/judge/](src/app/judge/) | [src/app/live_judge.py](src/app/live_judge.py) |
| 판정 기준 | [src/app/criteria/v3.7.yaml](src/app/criteria/v3.7.yaml) | [cases/live/l2_criteria_v4.json](cases/live/l2_criteria_v4.json) |
| 사람 판정 화면 | [src/app/review_app.py](src/app/review_app.py) | [src/app/live_compare.py](src/app/live_compare.py) |
| 정답 대조 | [scripts/truth_check.py](scripts/truth_check.py) | 해당 없음. 무신사 페이지에는 숨긴 정답 사이즈가 없다 |
| 3층 반복 실행 | [scripts/pick_stability.py](scripts/pick_stability.py), [scripts/stability.py](scripts/stability.py) | [scripts/poster_gaps.py](scripts/poster_gaps.py) |
| 버전 비교 보고서 | 해당 없음. 합성 데이터는 지시문 버전 비교를 하지 않았다 | [results/poster_gaps/1126_2139/report.md](results/poster_gaps/1126_2139/report.md) |
| 골든셋 후보 | [scripts/build_golden_draft.py](scripts/build_golden_draft.py) | [results/poster_gaps/1126_2139/golden_candidates.jsonl](results/poster_gaps/1126_2139/golden_candidates.jsonl) |

구매 이력 원문 `private/`와 무신사 대화 원문 `results/live/`는 올리지 않습니다. 키는 `.env`에만 둡니다. 이전 주차와 작업 지시서는 [archive/](archive/)와 [docs/](docs/)에 있습니다.

## 실행

```bash
source .venv/bin/activate
pip install -e .
pytest -q
```

합성 데이터 100건을 다시 돌리거나 판정하려면 비용이 듭니다. 이미 있는 기록은 건너뜁니다.

```bash
PYTHONPATH=src python scripts/run_batch.py cases/batch100/batch100_v1.jsonl --workers 4
PYTHONPATH=src python scripts/judge_batch.py
```

무신사 화면:

```bash
.venv/bin/streamlit run src/app/live_compare.py
```

## 결과 읽는 곳

| 파일 | 내용 |
|---|---|
| [results/batch100/summary.md](results/batch100/summary.md) | 질문 100개 실행, GPT 판정, 숨긴 정답, 조건 덮음 |
| [results/batch100/판정_40건.html](results/batch100/판정_40건.html) | 사람 40건과 GPT가 갈린 곳 |
| [results/stability_x5/summary.md](results/stability_x5/summary.md) | 같은 질문 5회 반복 |
| [results/live_judge/compare_l2-v4_gpt-4.1_1126_1055.md](results/live_judge/compare_l2-v4_gpt-4.1_1126_1055.md) | 무신사 대화 10개, 106칸 중 77칸 일치 |
| [results/poster_gaps/1126_2139/report.md](results/poster_gaps/1126_2139/report.md) | 시나리오 4개, 지시문 3종, 3회. 쇼핑 AI 2.28달러, 판정 4.20달러 |
| [EXPERIMENTS.md](EXPERIMENTS.md) | 배치 목록과 해석할 때 빼야 하는 기록 |

## 한계와 판정하지 않는 영역

[포스터 빈칸 보고서](results/poster_gaps/1126_2139/report.md)와 [확정 기준](cases/live/l2_criteria_v4.json)에 적힌 것입니다.

- 사람 판정자는 1명이다.
- 시나리오 4개, 반복 3회라 비율로 일반화하지 않는다.
- 판정이 갈린 29칸 중 6칸은 대화 전체를 봐야 보이는 문제다.
- 사이즈표, 소재, 후기 본문은 읽지 못해, 그 내용이 실제와 맞는지는 판정할 수 없다.
- 어떤 상품이 더 마음에 드는지, 말투와 문체, 검색 과정을 말로 드러내는 것은 판정하지 않는다.
- 3회 모두 같게 판정해도 틀릴 수 있다. 후기에 평가를 붙였는데 판정 AI가 통과시킨 후보는 골든셋에서 뺐다. [검토](results/poster_gaps/1126_2139/golden_review.md)

## 원칙

한 번에 한 가지만 바꿉니다. 프롬프트에 방어 문장을 더하는 것도 실험 변수입니다. 케이스의 통과 범위와 명확한 실패는 실행 전에 적습니다. “내가 고른 상품과 다르다”는 실패 사유가 아닙니다.
