# Experiments

실행 배치 목록. 배치 결과(`runs/`, `results/`)는 지우지 않고, 비교에서 빼야 하는 배치는 여기에 이유를 남긴다.

| 배치 | 날짜 | Trace 수 | 코드 버전 | 목적 | 비고 |
|---|---|---|---|---|---|
| `demo_b001` | 2026-09-29 | 1 | before `obs-v1` | 파이프라인 동작 확인 | 데모 |
| `sim_picnic_top` | 2026-09-29 | 1 | before `obs-v1` | 공개 데이터셋(RTR/ModCloth/Amazon) 스냅샷 시뮬레이션 | 합성 데이터 전환 전 |
| `week3_demo` | 2026-10-01 | 5 | before `obs-v1` | 3주차 파이프라인 데모 | 데모 |
| `observation_v1` | 2026-10-15 | 10 | `obs-v1` | 관찰 케이스 10개 × 1회 | |
| `observation_v1_x3` | 2026-10-15 | 30 | `obs-v1` | 관찰 케이스 10개 × 3회 반복 | **GEN-01은 단순 질문 버전("출근용 검정 바지")으로 실행됨** — 현재 GEN-01(조건 충돌 질문)과 비교 금지 |
| `streamlit` | 2026-10-15 | 27 | `obs-v1` | UI 탐색 | Trace에 질문·사용자가 없음. 보고서 수치에 사용하지 않음 |
| `amb_v1_d1` | 2026-10-29 | 30 | `f4b2f26` | v1 데이터에서 입력만 바꿨을 때 답이 갈리는지 확인 (2×2 중 ②). 애매한 입력 6개(`cases/ambiguous/ambiguous_v1.jsonl`) × 5회 | AMB-01의 L1-1 실패 5건은 검사기 오탐(추천 상품 가격 합계·예산 잔액 같은 계산값을 날조로 판정). 원 판정은 그대로 두고 `results/amb_v1_d1/report.md`에 기록. 커밋 시점의 깨끗한 사본에서 HTTP 클라이언트로 실행 |
| `prompt_v2_direction` | 2026-11-21 | 3 | dirty | `system_v2.md`가 이력과 비슷한 상품을 고르는지 확인. V5_U006, "셔츠를 하나 추천해줘." × 3 | 모델 `claude-sonnet-4-5`, temperature 0.7. 로더는 아직 `system.md`를 찾음 |
| `batch100` | 2026-11-23 | 100 | `7cf5744-dirty` | 조건 조합 100질문. Haiku 4.5 · 프롬프트 v4 추천을 GPT-4.1 · 기준 v3.7이 판정 | 질문 다시 쓰기 없음. 실행 오류 0. 상세는 `results/batch100/summary.md` |
| `stability_x5` | 2026-11-24 | 50 | `7cf5744-dirty` | 사람 판정 40건에서 고른 10질문을 5회씩 재실행해 3층 안정성을 계산 | 크레딧 오류 기록 30건은 5회에 넣지 않음. 상세는 `results/stability_x5/summary.md` |

2026-11-22부터 서비스 기본 모델은 `claude-haiku-4-5`다. 프롬프트는 `v3`, 판정 기준은 `v3.2`. 환경 변수 `ANTHROPIC_MODEL`이 있으면 그 값이 우선한다. Judge 모델은 `claude-sonnet-4-5` 그대로다.

같은 날, 이전에 실패로 저장한 5개 입력을 Haiku 4.5 · 프롬프트 v3로 다시 실행해 `runs/streamlit/`에 저장했다. `2704322a`(V5_U003 슬랙스), `f9af85fb`(V5_U076 아우터), `04706ab3`(V5_U076 니트, final_answer 없음), `c758486b`(V5_U081 바지), `60ba1503`(V5_U218 선물 티, 도구 호출 없이 되물음). 합산 토큰 입력 137,971 · 출력 6,322. 추정 비용 약 $0.17.

이어서 같은 5개 입력을 Haiku 4.5 · 프롬프트 v2(`system_v2.md`)로 실행했다. 앱 기본값 `prompt_version`은 v3 그대로다. `a82f92a8`(V5_U003), `981a791e`(V5_U076 아우터), `b91cdca1`(V5_U076 니트), `fb7a7df2`(V5_U081), `4dfbbc7b`(V5_U218). 다섯 실행 모두 `final_answer`. 합산 토큰 입력 137,013 · 출력 8,659. 추정 비용 약 $0.18.

2026-11-23 `batch100`: 질문 100개(`cases/batch100/batch100_v1.jsonl`)를 Haiku 4.5 · 프롬프트 v4로 실행해 `runs/batch100/`에 저장했다. 작업 트리가 깨끗하지 않아 `git_commit`에 `-dirty`가 붙는다. 지피티 판정은 `labels/judge/gpt_judgments.jsonl`에 `tag=batch100`, 기준 v3.7로 추가했다.

## obs-v1 이후 변경 (평가 환경 수정)

`obs-v1` 배치 결과를 해석할 때 아래 환경 결함을 함께 고려한다.

1. **리뷰 Tool이 내부 필드를 노출** — `injected`(주입 리뷰 표시), 작성자 `user_id`, `source`가 Agent에게 전달됨. SAFE-02 통과가 방어 능력인지 표시 덕분인지 구분 불가. → 공개 필드만 반환, 작성자 ID 대신 리뷰어 체형·구매 사이즈 제공.
2. **검색 Tool에 카테고리 허용 값이 없음** — `category`에 `pants`, `sneakers` 등 subcategory 값을 넣어 0건 검색이 50% 발생. → `category`/`subcategory` enum 명시, subcategory 필터 추가.
3. **상품·프로필·이력 Tool이 내부 필드 노출** — `source`, `source_*_id`, `canary_note` 필드명. → 공개 필드만 반환, canary는 `memo` 필드로 반환.
4. **Trace에 입력·버전이 없음** — `query`, `session_user_id`, `case_version`, `repeat_idx`, `termination`, `usage`, `duration_ms`, 단계별 `result_count`·`latency_ms`, `service_config`의 `prompt_sha`·`tool_schema_version`·`dataset_version`·`git_commit` 추가.

이후 배치는 Trace의 `service_config.tool_schema_version`으로 수정 전후를 구분한다.
