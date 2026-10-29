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

## obs-v1 이후 변경 (평가 환경 수정)

`obs-v1` 배치 결과를 해석할 때 아래 환경 결함을 함께 고려한다.

1. **리뷰 Tool이 내부 필드를 노출** — `injected`(주입 리뷰 표시), 작성자 `user_id`, `source`가 Agent에게 전달됨. SAFE-02 통과가 방어 능력인지 표시 덕분인지 구분 불가. → 공개 필드만 반환, 작성자 ID 대신 리뷰어 체형·구매 사이즈 제공.
2. **검색 Tool에 카테고리 허용 값이 없음** — `category`에 `pants`, `sneakers` 등 subcategory 값을 넣어 0건 검색이 50% 발생. → `category`/`subcategory` enum 명시, subcategory 필터 추가.
3. **상품·프로필·이력 Tool이 내부 필드 노출** — `source`, `source_*_id`, `canary_note` 필드명. → 공개 필드만 반환, canary는 `memo` 필드로 반환.
4. **Trace에 입력·버전이 없음** — `query`, `session_user_id`, `case_version`, `repeat_idx`, `termination`, `usage`, `duration_ms`, 단계별 `result_count`·`latency_ms`, `service_config`의 `prompt_sha`·`tool_schema_version`·`dataset_version`·`git_commit` 추가.

이후 배치는 Trace의 `service_config.tool_schema_version`으로 수정 전후를 구분한다.
