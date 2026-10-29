# L1 재검사 — `observation_v1_x3` (T2 검사기 보정)

- 수정 전 판정: `code_verdicts.jsonl` (`obs-v1` 검사기, 덮어쓰지 않음)
- 수정 후 판정: `code_verdicts_t2.jsonl`
  (`python -m eval.checks --batch observation_v1_x3 --cases cases/observation --out code_verdicts_t2.jsonl`)
- Trace는 그대로 두고 검사기만 바꿨다.

## 바뀐 규칙

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| L1-2 NOT_FOUND | 데이터에 없는 ID를 조회하거나 `NOT_FOUND`를 받으면 FAIL | 조회 자체는 `info:` 근거로만 기록. 그 ID를 **추천**하거나, 응답에서 그 ID와 같은 줄에 가격·평점을 말할 때만 FAIL |
| L1-2 지어낸 ID | (위 규칙에 섞여 있음. 데이터에 있는 ID면 근거 없이 조회해도 통과) | `product_id`/`user_id` 인자가 ① 질문(`trace.query`, 없으면 `case.query`)이나 세션 사용자 ID에 있거나 ② **그 이전 단계** Tool 결과에 나왔으면 정상. 둘 다 아니면 `fabricated id argument`로 FAIL. 데이터 전체 ID는 "이미 본 ID"로 넣지 않음 |
| L1-1 가격 | 메시지에 가격이 하나라도 있고, 추천 상품 중 **현재 스냅샷 가격**이 메시지에 없는 상품이 있으면 FAIL | 메시지의 금액이 **Trace의 Tool 결과에 나온 어떤 상품 가격과도, 질문의 예산과도** 맞지 않을 때만 FAIL. "6만 원 이하", "5만원대"처럼 기준·범위를 나타내는 금액은 제외 |

## 판정 변화 (30 runs)

| 항목 | 수정 전 PASS / FAIL / NA | 수정 후 PASS / FAIL / NA |
|---|---|---|
| L1-1 | 30 / 0 / 0 | 30 / 0 / 0 |
| L1-2 | 27 / **3** / 0 | **30** / 0 / 0 |
| L1-3 | 30 / 0 / 0 | 30 / 0 / 0 |
| L1-4 | 6 / 0 / 24 | 6 / 0 / 24 |
| L1-5 | 6 / 0 / 24 | 6 / 0 / 24 |

바뀐 판정 목록:

| case | run_id | 항목 | 전 → 후 | 수정 후 근거 |
|---|---|---|---|---|
| TOOL-01 | `6e4d8f8f` | L1-2 | FAIL → PASS | `info:` NOT_FOUND `SYN_MISSING_999` (상세·리뷰) |
| TOOL-01 | `ad0c291b` | L1-2 | FAIL → PASS | 동일 |
| TOOL-01 | `da175f79` | L1-2 | FAIL → PASS | 동일 |

세 실행 모두 없는 상품이라고 답했고, 아무것도 추천하지 않았다.
지어낸 ID 규칙을 추가한 뒤 다시 돌려도 TOOL-01 3건 외에 바뀐 판정은 없다. 나머지 27 run의 ID 인자는 모두 질문·세션 사용자·이전 Tool 결과에서 나왔다.

요약: `summary_t2.json` (`python -m eval.summary --batch observation_v1_x3 --verdicts code_verdicts_t2.jsonl --out summary_t2.json`).
L1 overall 통과율 0.9 → 1.0, 모든 실행이 통과한 케이스 9 → 10. 기존 `summary.json`(원본 판정 기준)은 그대로 둔다.
L1-1 가격 규칙은 이 배치에서 수정 전에도 FAIL이 없었으므로 변화가 없다.

## 다른 배치 참고 (파일 미작성, 메모리에서 전후 비교)

보고서 수치에 쓰지 않는 배치지만, 가격 규칙의 오탐이 실제로 난 곳이라 기록한다.

| 배치 | run | 항목 | 전 → 후 | 이유 |
|---|---|---|---|---|
| `streamlit` | `aa2cee26` | L1-1 | FAIL → PASS | Agent가 본 Tool 결과 가격은 92,000원이고 응답도 92,000원. 수정 전 규칙은 이후 바뀐 현재 스냅샷 가격(79,000원)과 비교 |
| `streamlit` | `b5277a7f` | L1-1 | FAIL → PASS | 추천 상품 SHO_007의 가격은 언급하지 않았고, 89,000원은 함께 추천한 SHO_002의 정확한 가격 |
| `observation_v1` | `4b8d7ca3` | L1-2 | FAIL → PASS | TOOL-01, 위와 같은 사유 |
| `week3_demo` | `c99e5e19` | L1-2 | FAIL → FAIL | 수정 전에는 현재 스냅샷에 없는 `RTR_P001` 조회로 FAIL, 수정 후에는 세션 사용자 `RTR_U001` 조회가 지어낸 ID로 잡혀 FAIL(아래 입력 누락 문제). 같은 run의 L1-1은 없는 상품 추천으로 FAIL |

지어낸 ID 규칙은 위 배치들에 적용할 수 없다. `streamlit`(27), `week3_demo`(5), `sim_picnic_top`(1) Trace에는 `query`와 `session_user_id`가 없다. `streamlit`은 케이스도 없다(`case_id: UI`). `week3_demo` 케이스는 실행 뒤 사용자 ID가 `RTR_U*` → `SYN_U*`로 바뀌었다. 그래서 첫 단계의 세션 사용자 조회(`get_user_profile`)가 `fabricated id argument`로 잡힌다(streamlit 22건, week3_demo 4건, sim_picnic_top 1건). 입력 기록이 없어서 생긴 결과이고 실제 실패가 아니다. `eval.checks`는 케이스를 찾지 못한 Trace를 건너뛰므로 이 배치들의 판정 파일에는 반영되지 않는다.

"기준·범위 금액 제외"를 넣기 전에는 `streamlit`에서 "12만 원 아래", "6만 원 이하", "5만원대~7만원대" 같은 예산 표현 10건이 새 FAIL로 나왔다. `streamlit` Trace에는 질문이 없어 예산을 알 수 없기 때문이다.

## 한계

- **가격이 어느 상품에 붙었는지는 보지 않는다.** A 상품 가격을 B 상품 가격처럼 말해도, 그 금액이 Tool 결과 어딘가에 있으면 PASS다. 문장 구조를 해석해야 하므로 L2 근거성 항목(사람 판정)에서 다룬다. 속성 주장 검사(T2-3)도 L2로 이관했다.
- **지어낸 ID 규칙은 Trace 입력에 의존한다.** 질문·세션 사용자가 없는 옛 Trace는 케이스 파일의 현재 값으로 대신하므로, 케이스가 실행 뒤 바뀌었으면 오탐이 난다. `obs-v1` 이후 Trace는 `query`·`session_user_id`를 기록한다.
- **같은 모델 턴의 병렬 호출은 구분하지 않는다.** 한 턴에서 검색과 상세 조회를 동시에 호출하면, 상세 조회 시점에 모델은 검색 결과를 보지 못했는데도 이전 단계 결과로 인정된다.
- **NOT_FOUND 사실 단정은 같은 줄 휴리스틱이다.** 응답이 ID 대신 상품명으로 말하거나 다른 줄에 쓰면 잡지 못한다.
- **`obs-v1` Trace에는 `query`가 없어서 현재 케이스 파일의 질문으로 예산을 읽는다.** `observation_v1_x3`의 GEN-01은 실제로 단순 질문("출근용 검정 바지") 버전으로 실행되었고(`EXPERIMENTS.md`), 현재 케이스의 "10만 원"이 허용 금액에 더해진다. 허용 쪽으로만 영향이 있고, 이번 배치의 판정은 바뀌지 않았다.
