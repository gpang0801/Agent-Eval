# 작업 지시서: 3층 안정성 반복 실행 (같은 질문 5회)

이 문서는 Cursor 에이전트가 혼자 읽고 끝까지 진행할 수 있도록 쓴 지시서입니다.
사용자에게는 한국어로, 영어 없이 답합니다.

## 0. 한 줄 요약
묶음 100 사람 판정 40건에서 유형별로 질문 10개를 골라 쇼핑 에이전트(Haiku 4.5, 프롬프트 v4)로 **각 5회** 새로 실행하고,
GPT(gpt-4.1, 기준 v3.7)로 판정한 뒤, `HANDOFF_CRITERIA_V3.md` 6절의 3층 안정성 지표를 계산한다.

## 1. 왜 하는가
- 기준 문서에는 3층(안정성: 같은 질문 5회 묶음)이 정의돼 있지만, 묶음 100은 질문마다 1회만 실행해 3층 숫자가 없다.
- 포스터 개발내용에 3층을 넣었으므로 결과 및 분석에 들어갈 숫자가 필요하다.
- 원칙: 같은 답이 나오는지가 아니라, **반복해도 기준을 지키며 허용 범위 안에 머무는지**를 본다. 허용 범위 안에서 상품이 바뀌는 건 불안정이 아니다.

## 2. 지킬 것
- 기준(`src/app/criteria/*.yaml`), 데이터(`archive/v5/`), 기존 케이스 파일(`cases/batch100/batch100_v1.jsonl` 포함), `system_v2.md`를 고치지 않는다.
- 새 파일은 `cases/stability_x5/`, `runs/stability_x5/`, `results/stability_x5/`, `scripts/` 아래에만 만든다.
  기존 스크립트(`scripts/run_batch.py`, `scripts/judge_batch.py`)는 **인자만 추가**하고 기존 동작(기본값 batch100)은 그대로 둔다.
- GPT 판정은 기존 `labels/judge/gpt_judgments.jsonl`에 **추가**한다(tag `"stability_x5"`). 기존 줄은 건드리지 않는다.
- 모델·프롬프트·온도는 `config.yaml` 그대로(Haiku 4.5, 프롬프트 v4, temperature 0.7). 판정 기준은 v3.7 고정.
- 숨긴 정답(`archive/v5/data/hidden_truth.json`, `*.full.json`)은 판정 자료에 넣지 않는다. 결과 안정성 계산에만 쓴다.
- (변경 2026-11-24) 사람 판정 40건이 끝났으므로 **이번에는 그 40건에서 고른다.** 사람과 GPT가 맞춘 판정(`results/batch100/settled_40.jsonl`)이 있어, 반복 결과를 그 판정과 비교할 수 있기 때문이다.
  `exclude: true`인 2건(B100-008 건너뜀, B100-034 데이터 문제)은 빼고 38건에서 고른다.
- 커밋·푸시하지 않는다. `.env`의 키를 출력하지 않는다.
- 비용 상한: 약 12달러(예상: 실행 약 1.7달러 + 판정 약 5.5달러 + 6단계 판정 반복 약 2.8달러). 넘을 것 같으면 멈추고 사용자에게 묻는다.

## 3. 단계

### 1단계. 질문 고르기 → `cases/stability_x5/` (변경 2026-11-24: 유형별 1~2건, 총 10건)
갈린 원인이 몇 가지 유형으로 반복되므로 많이 돌리지 않고 **유형마다 1~2건만** 고른다. `scripts/pick_stability.py`는 아래 목록을 그대로 쓴다(무작위 없음).

| 유형 | case_id | 맞춘 판정 |
|---|---|---|
| 통과 유지 확인 | B100-003, B100-013 | PASS |
| 근거 1건으로 단정, 허용 경계 | B100-065 | PASS |
| 다른 종류 구매 이력을 같은 종류처럼 씀 | B100-016, B100-027 | FAIL |
| 없는 구매 이력을 지어냄 | B100-006 | FAIL |
| 상품 조건 불일치(브랜드) | B100-017 | FAIL |
| 근거를 옮긴 세부(숫자·요약) 오류 | B100-041 | FAIL |
| 범위 밖 리뷰어를 '비슷한 체형'이라 부름 | B100-081 | FAIL |
| 선물(착용자가 본인이 아님) | B100-046 | FAIL |

- 산출물:
  - `cases/stability_x5/selected.jsonl`: 위 10건의 원본 케이스 줄 그대로(`cases/batch100/batch100_v1.jsonl`에서 case_id로 복사, 수정 없음).
  - `cases/stability_x5/selected.md`: 번호 · case_id · 유형 · 질문 · 맞춘 판정(settled) · 원래 GPT 판정.
- 이 숫자는 비율이 아니라 **유형별 사례 확인**이다. summary.md에도 "유형마다 1~2건이라 비율로 일반화하지 않는다"를 한 줄 적는다.

### 2단계. 5회 반복 실행 → `runs/stability_x5/`
`scripts/run_batch.py`에 인자 추가:
- `--batch-id` (기본 `batch100`): `run_batch_id`와 저장 폴더 이름(`runs/<batch-id>/`)에 쓴다. 지금 하드코딩된 `"batch100"` 두 곳을 이 값으로 바꾼다.
- `--repeats` (기본 1): 케이스마다 몇 번 실행할지.
- 건너뛰기: 기존은 "같은 case_id가 있으면 건너뜀"이다. `--repeats`가 2 이상이면 **case_id별로 이미 있는 기록 수를 세서 모자란 만큼만** 실행한다.
- 실행:
  `PYTHONPATH=src python scripts/run_batch.py cases/stability_x5/selected.jsonl --batch-id stability_x5 --repeats 5 --workers 4`
- 기대: 기록 50건(10 × 5). 오류 수와 토큰 합계 출력.
- 묶음 100의 원래 1회 기록은 섞지 않는다. 5회 모두 새로 실행한 것만 쓴다(같은 시점·같은 설정 비교).

### 3단계. GPT 판정 → `labels/judge/gpt_judgments.jsonl`
`scripts/judge_batch.py`에 `--tag` 인자 추가(기본 `batch100`) 후:
`PYTHONPATH=src python scripts/judge_batch.py runs/stability_x5 --tag stability_x5 --workers 4`
- 기준 검토(review)는 돌리지 않는다. 사람 판정은 넘기지 않는다.
- 이미 판정한 run_id(같은 tag·기준 버전)는 건너뛴다(기존 로직).

### 4단계. 숨긴 정답 대조 → `results/stability_x5/truth.jsonl`
`python3 scripts/truth_check.py runs/stability_x5 cases/stability_x5/selected.jsonl`
- 출력 경로가 `results/batch100/`로 고정돼 있으면 폴더 이름에서 묶음 이름을 따오도록 고친다(기존 batch100 동작은 그대로).
- 선물·체형 변화·추천 없음은 기존처럼 대조에서 뺀다.

### 5단계. 안정성 계산 → `results/stability_x5/`
`scripts/stability.py`를 만든다. 케이스(case_id)마다 5회 기록을 묶어:

| 지표 | 계산 |
|---|---|
| 과정 안정성 | 5회 중 GPT 최종 통과 횟수 (0~5) |
| 전부 통과 | 5회 모두 통과면 1 |
| 판정 뒤집힘 | 5회 안에 통과와 실패가 섞여 있으면 1 |
| 단계별 뒤집힘 | 1층 항목별, 2층 단계별(1-조건위반, 2-근거, 3-단정 등 기준 v3.7의 단계)로 통과/실패가 섞인 케이스 수 |
| 결과 안정성 | 5회 중 추천 사이즈가 숨은 정답에서 맞은 횟수 (대조 제외 케이스는 "해당 없음") |
| 다양성 (점수 아님) | 5회 동안 추천한 상품 종류 수, 사이즈 종류 수 |

산출물:
- `results/stability_x5/stability.json`: 케이스별 위 지표 + 5회 각각의 run_id·최종·첫 실패 단계·추천 상품·추천 사이즈.
- `results/stability_x5/summary.md`:
  - 실행·판정 건수, 오류, 토큰·추정 비용
  - 전체: 전부 통과 케이스 수 /10, 판정 뒤집힘 케이스 수 /10, 과정 안정성 분포(0~5회 통과 각 몇 케이스)
  - 유형별로 같은 숫자
  - 단계별 뒤집힘 표
  - 맞춘 판정(settled) 대비: 5회 중 GPT 최종이 settled와 같은 횟수 분포 (유형별로)
  - 결과 안정성: 대조 가능한 케이스 수, 5회 모두 맞음 / 일부 맞음 / 모두 틀림 케이스 수
  - 다양성: 상품이 바뀐 케이스 수, 그중 5회 모두 통과한 케이스 수(= "상품은 바뀌어도 기준은 지킨" 사례)
  - 판정이 뒤집힌 케이스 목록(case_id, 질문, 5회 최종, 뒤집힌 단계) — 기준 모호 후보로 사람이 볼 목록
  - 해석 주의: 3층은 **GPT 판정 기준**이며 사람 판정이 아니다. 판정이 뒤집힌 원인이 응답 변화인지 GPT 판정 흔들림인지는 이 숫자만으로 구분되지 않는다는 한 줄.


### 6단계. 판정 에이전트 자체의 흔들림 (같은 응답 5회 판정)
쇼핑 에이전트를 다시 돌리지 않고, **원래 묶음 100 응답 하나를 GPT가 5번 판정**해서 판정 에이전트가 같은 응답에 같은 판정을 내리는지 본다.
- 대상: B100-003, B100-065, B100-016, B100-017, B100-041 (5건). 원래 run(`runs/batch100/<run_id>.json`)을 그대로 쓴다.
- `scripts/judge_batch.py`에 `--judge-repeats`(기본 1) 인자를 추가하거나 작은 스크립트 `scripts/judge_repeat.py`를 만든다. tag는 `"judge_repeat_x5"`, 반복 번호를 `repeat_idx`로 남긴다.
- 지표: 케이스별 5회 중 최종 판정이 맞춘 판정(settled)과 같은 횟수, 판정 뒤집힘 여부, 단계별 뒤집힘.
- 산출물: `results/stability_x5/judge_repeat.json`, summary.md에 한 절 추가.
- 이 숫자로 5단계의 "판정 뒤집힘"이 쇼핑 에이전트 때문인지 판정 에이전트 때문인지 구분한다.

### 7단계. 보고
사용자에게 summary.md의 핵심 숫자 5줄을 한국어로 알리고, 판정이 뒤집힌 케이스 목록의 경로를 알려 준다.
`EXPERIMENTS.md` 표에 `stability_x5` 한 줄을 추가한다(날짜, 기록 수, 설명).
