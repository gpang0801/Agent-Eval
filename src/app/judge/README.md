# 판정용 LLM (두 번째 판정자)

사람과 같은 자료, 같은 기준 문서로 따로 판정하고, 판정하면서 드러난 기준의 문제를 수정안으로 낸다. 기준 문서는 사람만 고친다.

## 구성 (근거가 된 연구)

| 부분 | 하는 일 | 근거 |
|---|---|---|
| 항목 판정 | 기준 항목 6개를 각각 따로 판정(true/false + 이유 + 애매함 표시). 처음 false인 단계는 코드가 정함 | HealthBench 채점 프롬프트(OpenAI simple-evals, MIT)를 옮김 |
| 기준 검토 | 6개 판정 뒤 한 번: 빠진·애매한·겹치는 기준, 정답이 없는 것을 판정하는 기준, 경계 사례를 찾아 수정안 제안 | EvalGen(Shankar 외 2024)의 criteria drift |
| 승인 | 사람이 제안을 승인·거절하고, 승인한 것만 기준 문서에 옮겨 버전을 올림 | EvalGen의 사람 확인 단계 |
| 의논 | 갈린 단계를 대화로 다시 봄. 인용 없이 생각을 바꾸지 않음 | 하이퍼커넥트 PM·엔지니어 합의 과정 |

기준 문서: `src/app/criteria/<버전>.yaml` — 단계마다 `rubric_item`(판정용 LLM이 보는 기준 문장), `free`(판정하지 않는 것), `boundary_cases`(사례로 정한 경계). 사람 판정 화면과 같은 파일이다.
`spec.md`는 사람이 참고하는 서비스 설명이며 판정 프롬프트에는 들어가지 않는다.

## 저장 파일 (모두 덧붙이기만 함)

| 파일 | 내용 |
|---|---|
| `labels/judge/gpt_judgments.jsonl` | 항목 판정 결과 (`method: healthbench_per_item`) |
| `labels/judge/gpt_reviews.jsonl` | 기준 수정 제안 |
| `labels/judge/proposal_decisions.jsonl` | 제안 승인·거절 기록 |
| `labels/judge/gpt_chats.jsonl` | 대화 의논 기록 |

## 실행

```bash
PYTHONPATH=src .venv/bin/python -m app.judge.cli judge --run 7b80fcd3 --dry-run   # 길이만 확인
PYTHONPATH=src .venv/bin/python -m app.judge.cli judge --run 7b80fcd3             # 항목 판정 6회 + 기준 검토 1회
PYTHONPATH=src .venv/bin/python -m app.judge.cli judge --labeled                  # 사람이 같은 기준으로 판정한 실행 전부
PYTHONPATH=src .venv/bin/python -m app.judge.cli compare                          # 사람과 단계별 비교
PYTHONPATH=src .venv/bin/python -m app.judge.cli proposals                        # 제안 모아 보기 (유형·단계별 개수)
PYTHONPATH=src .venv/bin/python -m app.judge.cli decide --id <제안 id> --approve --note "이유"
PYTHONPATH=src .venv/bin/python -m app.judge.cli planted --run <사람이 통과로 판정한 실행>
.venv/bin/streamlit run src/app/judge_chat.py --server.port 8502                  # 판정·제안·대화 화면
```

## 지킬 것

1. 기준을 고칠 때는 기준 문서만 고친다. `prompts.py`에 사례별 지시를 덧붙이면 판정자가 사람을 흉내 낸다.
2. 비교는 같은 기준 버전끼리만 한다.
3. 판정 템플릿이 바뀌면 `judge_prompt_sha`가 바뀐다. 다른 판정자로 보고 따로 비교한다.
4. 심은 실패 시험은 사람이 통과로 판정한 실행에만 쓴다.

## 대화로 의논하기 (판정 의논 화면)

```bash
.venv/bin/streamlit run src/app/judge_chat.py --server.port 8502
```

1. 왼쪽에서 실행을 고릅니다. `사람✓ GPT✓` 표시는 같은 기준 버전의 판정이 있다는 뜻입니다.
2. GPT 첫 판정이 없으면 "GPT 첫 판정 실행"을 누릅니다. 첫 판정은 사람 판정을 보지 않고 확정됩니다.
3. 두 판정 표에서 엇갈린 단계(⚠)를 확인하고 "의논 시작"을 누르면, 자료와 두 판정을 GPT에 넘기고 GPT가 갈린 이유를 먼저 정리합니다.
4. 이후는 사람과 대화하듯 질문하고 반박합니다. GPT는 자료를 인용하지 못하면 생각을 바꾸지 않고, 기준이 애매하다고 보면 "기준 수정 제안:"을 냅니다.
5. 끝나면 결론(기준이 애매함 / GPT가 틀림 / 내가 틀림 / 합의 안 됨)과 기준 수정 제안을 저장합니다 → `labels/judge/gpt_chats.jsonl`
6. 기준 문서(`criteria/<버전>.yaml`, `spec.md`)는 사람이 직접 고칩니다. 대화가 파일을 바꾸지 않습니다.
