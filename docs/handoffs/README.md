# 작업 지시서

에이전트가 혼자 읽고 진행하도록 쓴 지시서입니다. 실행 기록은 여기에 없고 `runs/`, `results/`에 있습니다.

| 파일 | 한 일 |
|---|---|
| [HANDOFF_CRITERIA_V3.md](HANDOFF_CRITERIA_V3.md) | 1층은 치명적 오류, 2층은 처음 틀린 단계, 3층은 같은 질문 5회의 일관성으로 기준 3판을 반영한다. |
| [HANDOFF_BATCH100.md](HANDOFF_BATCH100.md) | 판정이 달라지는 조건이 고루 나오게 질문 100개를 만들고, 쇼핑 AI 실행 뒤 GPT 판정과 숨긴 정답을 대조한다. |
| [HANDOFF_STABILITY.md](HANDOFF_STABILITY.md) | 사람 판정 40건에서 고른 질문 10개를 5회씩 다시 실행해, 판정이 뒤집히는 정도를 계산한다. |
| [HANDOFF_POSTER_GAPS.md](HANDOFF_POSTER_GAPS.md) | 포스터에 비어 있던 다섯 칸을 시나리오 4개, 지시문 두 버전, 3회 반복으로 한 번에 확인한다. |
| [NEXT_TASKS.md](NEXT_TASKS.md) | 관찰 실험 직후 남은 코드 작업 순서. 배치 요약, 검사기 오탐, 속성 주장을 2층으로 옮기는 일이다. |

구현 명세는 [../spec_v4.md](../spec_v4.md)에 있다.
