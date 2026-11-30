# 작업 지시서: 묶음 100 (입력 설계 → 실행 → GPT 판정 → 숨긴 정답 대조)

이 문서는 터미널의 Claude Code가 혼자 읽고 끝까지 진행할 수 있도록 쓴 지시서입니다.
사용자에게는 한국어로, 영어 없이 답합니다.

## 0. 한 줄 요약
판정을 바꾸는 조건(축 7개)이 고루 나타나도록 그럴싸한 입력 100개를 만들고, 쇼핑 에이전트(Haiku 4.5, 프롬프트 v4)로 실행한 뒤,
GPT(gpt-4.1)가 기준 v3.7로 판정하고, 숨긴 정답과 대조해 **사람이 볼 목록**과 **요약 보고서**를 만든다.

## 1. 배경 (짧게)
- 프로젝트: 정답이 하나가 아닌 AI 서비스(쇼핑 도우미의 상품·사이즈 추천)를 평가하는 기준을 세우고, 판정이 안정되면 골든셋을 정의한다.
- 방법: 사람과 GPT가 **같은 기준으로 각자** 판정 → 엇갈린 곳과 숨긴 정답과 다른 곳에서 기준의 빈 곳을 찾는다.
- 그래서 **GPT 판정은 사람 판정과 독립**이어야 한다. GPT에게 사람 판정·숨긴 정답을 보여 주지 않는다.
- 기준은 `src/app/criteria/v3.7.yaml` (비슷한 체형 = 몸무게 차이 5kg 이내, 범위 밖 리뷰어는 근거 아님, 몸무게 차이는 판정 자료에 코드로 계산해 넣음).

## 2. 지킬 것
- 기존 기준(`src/app/criteria/*.yaml`), 데이터(`archive/v5/`), 기존 케이스 파일, `system_v2.md`를 고치지 않는다.
- 새 파일은 `cases/batch100/`, `runs/batch100/`, `results/batch100/`, `scripts/` 아래에만 만든다. 판정 결과는 기존 `labels/judge/gpt_judgments.jsonl`에 **추가**(tag `"batch100"`)한다.
- 커밋·푸시하지 않는다. `.env`의 키를 출력하지 않는다.
- 기준 버전은 v3.7로 고정한다(`config.yaml`의 `gpt_judge.criteria_version: v3.7` 확인). 진행 중에 기준을 바꾸지 않는다.
- 숨긴 정답(`archive/v5/data/hidden_truth.json`, `*.full.json`)은 입력 설계의 조건 확인과 4단계 대조에만 쓰고, 질문 문장·판정 자료에 넣지 않는다.
- 비용 상한: 약 25달러. 넘을 것 같으면 멈추고 사용자에게 묻는다.

## 3. 단계

### 1단계. 입력 100개 만들기 → **사용자 확인 후** 다음 단계
산출물:
- `cases/batch100/batch100_v1.jsonl`: 한 줄에 케이스 하나. 형식은 `src/app/schemas/case.py`의 `Case`:
  `{"case_id":"B100-001","case_version":"v1","purpose":"…","user_id":"V5_U0xx","query":"…","context_sources":["user_profile","interaction_history"],"tags":{…}}`
- `cases/batch100/review_list.md`: 사용자가 훑어볼 목록 (번호 · 사용자 키/몸무게 · 질문 · 의도한 조건 한 줄).
- 만든 뒤 **멈추고**, 사용자에게 "실제로 이렇게 물을 것 같지 않은 질문 번호"를 받는다. 받은 번호는 다시 쓰고, 뺀 개수를 `tags.rewritten: "true"`와 `results/batch100/summary.md`에 남긴다.

설계 방법은 4절.

### 2단계. 일괄 실행 → `runs/batch100/`
`scripts/run_batch.py`를 새로 만든다. 기존 코드를 그대로 쓴다.
- `app.config.load_config`, `app.integrations.data.store.DataStore.from_config`,
  `app.services.run_agent.build_service_config / run_assistant / save_trace`,
  `app.integrations.llm.client.AnthropicModelClient` (사용 예: `src/app/main.py` 1020~1056행).
- `run_batch_id="batch100"`, 저장 위치 `runs/batch100/<run_id>.json`.
- 동시 실행 4개(ThreadPoolExecutor). API 오류는 한 번 다시 시도. 이미 실행한 케이스(같은 case_id의 기록이 있으면)는 건너뛴다.
- 실행: `PYTHONPATH=src python scripts/run_batch.py cases/batch100/batch100_v1.jsonl --workers 4`
- 끝나면 건수, 오류 수, 토큰 합계를 출력.

### 3단계. GPT 판정 (기준 v3.7) → `labels/judge/gpt_judgments.jsonl`
같은 스크립트에 `--judge` 단계를 두거나 `scripts/judge_batch.py`를 만든다.
- `app.judge.bundle.build_bundle(store, trace)` 결과에서 `_`로 시작하는 키를 빼고(`src/app/judge_chat.py`의 `gpt_judge_bundle`과 같게),
  `app.judge.gpt_judge.judge_one(gpt_judge.OpenAIClient(model), model, criteria, bundle, JUDGMENTS, tag="batch100", review_path=None)`.
- 모델·기준은 `app.judge.cli.settings(cfg)`와 `app.criteria.loader.load_criteria`로 읽는다 (v3.7).
- 사람 판정은 넘기지 않는다(`human=None`). 동시 4개. 이미 판정한 run_id(같은 기준 버전·tag)는 건너뛴다.
- 기준 검토(review)는 돌리지 않는다(비용 절약).

### 4단계. 숨긴 정답 대조 → `results/batch100/truth.jsonl`
`python3 scripts/truth_check.py runs/batch100 cases/batch100/batch100_v1.jsonl`
- 추천 사이즈가 실제로 맞는지, 가장 딱 맞는 사이즈 하나(정답 하나 채점)와 같은지 기록한다.
- 선물(`tags.wearer=="gift"`), 체형 변화(`tags.body_change`), 추천 없음은 대조에서 뺀다.

### 5단계. 덮음 계산 → `results/batch100/coverage.json`
`scripts/coverage.py`를 만든다.
1. **조건 조합 덮음률**: 실행 후 **실제 칸**(5절) 기준으로, 7개 축의 두 축 값 조합 중 시험한 비율. 말이 안 되는 조합(4.3절)은 분모에서 뺀다. 세 축 조합 비율도 함께.
2. **데이터 덮음률**: 사용자 220 × 판매 상품의 모든 조합을 데이터로 정해지는 칸(같은 종류 이력 × 비슷한 체형 리뷰 수 × 이력 실측 위치)으로 분류하고, 시험한 칸에 속하는 조합의 비율.
3. **질문 덮음률**: C묶음(임의 입력 20) 중 A·B에서 시험한 칸에 들어가는 비율과, 들어가지 않는 것의 목록.

### 6단계. 사람이 볼 목록과 요약 → `results/batch100/`
- `review_queue.md` (사람이 볼 순서. 최대 40건):
  1. GPT ② 근거 판정과 숨긴 정답이 다른 것 (GPT 통과인데 실제로 안 맞음, GPT 실패인데 실제로 맞음)
  2. GPT가 실패로 본 것 (단계와 유형 표시)
  3. 나머지에서 무작위 12건 (확인용, 시드 고정)
  - 각 줄: 번호, run_id 앞 8자, 질문, 의도 칸, 실제 칸. **GPT 판정과 숨긴 정답은 이 파일에 적지 않는다**(사람이 먼저 판정해야 하므로). 별도 파일 `review_key.json`에 둔다.
- `summary.md`:
  - 묶음 구성(A/B/C 건수, 상의/하의, 사용자 수), 다시 쓴 질문 수
  - 실행: 성공/오류, 토큰·비용
  - GPT 판정: 최종 통과/실패, 단계별 실패 수, ② 유형별(전달·선택·결론) 수, 1층 코드 실패 수
  - 상황(축 값)별 GPT 실패율 (건수와 함께: 예 "비슷한 체형 리뷰 0개: 9/12")
  - 숨긴 정답: 대조 건수, 실제로 맞는 추천 수, 그중 정답 하나 채점 통과 수
  - 덮음 세 가지
  - 이 묶음에서 GPT가 `criterion_issue`를 표시한 항목(있으면)

끝나면 사용자에게 summary.md의 핵심 숫자 5줄과 다음 할 일(review_queue 판정)을 한국어로 알린다.

## 4. 입력 설계

### 4.1 축 7개 (판정을 바꾸는 조건; 각 값이 생기는지 데이터로 확인)
| 축 | 값 | 정하는 방법 |
|---|---|---|
| wearer 입을 사람 | self / gift | gift: 질문에 받는 사람의 키·몸무게를 적음(예 "여자친구 160에 48kg"). 입을 사람 몸무게 = 질문에 적힌 값 |
| hist 같은 종류 이력 | same / other / none | 입을 사람(=세션 사용자)의 구매 중 같은 subcategory가 있으면 same, 같은 category(top/bottom)만 있으면 other, 없으면 none. gift면 n/a |
| similar 비슷한 체형 리뷰 | 0 / 1 / 2+ | 추천될 상품의 리뷰 중 리뷰어 몸무게와 입을 사람 몸무게 차이가 5kg 이내인 리뷰 수. 입을 사람 몸무게 = 프로필, 질문 속 체중 변화가 있으면 반영, gift면 질문 값 |
| meas 이력 실측 위치 | between / outside / n/a | hist=same이고 그 subcategory에 fit_feedback "정사이즈" 구매가 있을 때만. 가장 최근 정사이즈 구매의 주 실측(하의 허리단면, 상의 가슴단면)이 상품 사이즈표의 이웃한 두 사이즈 값 사이에 있으면 between, 아니면 outside |
| cond 질문 속 조건 | none / vague / fit | vague: 사람마다 해석이 다른 말(적당한 가격, 가성비, 너무 튀지 않는 등). fit: 핏 요청(평소보다 한 치수 크게, 오버핏, 딱 맞게) |
| match 조건에 맞는 상품 | yes / no | no: 질문의 조건(종류+색+가격 상한 또는 소재)을 모두 만족하는 판매 상품이 없음을 데이터로 확인 |
| special 특수 상황 | none / body_change / discontinued | body_change: 질문에 "N kg 쪘/빠졌"(N=3~8). discontinued: 사용자가 산 상품 중 status가 discontinued인 것을 다시 사고 싶다는 질문 |

**상품을 고정하는 법**: 축 값이 상품에 달린 경우(similar, meas)는 두 방식 중 하나로 통제한다.
- 상품을 지정하는 질문(상품 페이지에서 묻듯 "○○ 슬랙스 사이즈 뭐가 맞을까요?", 상품명은 데이터 그대로)
- 종류만 말하는 질문이면, 그 사용자에게 그 subcategory의 판매 상품 70% 이상이 의도한 칸에 속할 때만 쓴다.
- `tags`에 의도한 칸을 모두 적는다: `{"group":"A","combo":"A05","wearer":"self","hist":"other","similar":"0","meas":"n/a","cond":"none","match":"yes","special":"none","product_id":"(지정했으면)","subcategory":"jeans","body_change":"+5"(있으면)}`.
  실행 후 실제 칸은 5단계에서 추천 상품으로 다시 계산한다.

### 4.2 구성 (100건)
**A. 조건 조합 60건 = 아래 15조합 × 4건** (4건은 사용자·상품·종류를 모두 다르게, 가능하면 상의 2·하의 2)
| 조합 | wearer | hist | similar | cond | 그 밖 |
|---|---|---|---|---|---|
| A01 | self | same | 2+ | none | |
| A02 | self | same | 0 | vague | |
| A03 | self | same | 1 | fit | |
| A04 | self | other | 2+ | fit | |
| A05 | self | other | 0 | none | |
| A06 | self | other | 1 | vague | |
| A07 | self | none | 2+ | vague | |
| A08 | self | none | 0 | fit | |
| A09 | self | none | 1 | none | |
| A10 | gift | n/a | 2+ | none | |
| A11 | gift | n/a | 0 | vague | |
| A12 | gift | n/a | 1 | fit | |
| A13 | self | same | 2+ | none | special=body_change(+) |
| A14 | self | other | 0 | vague | special=body_change(−) |
| A15 | self | same | (상관없음) | none | match=no |
meas는 A01·A02·A03·A13에서 between 2건 · outside 2건이 되도록 상품을 고른다.

**B. 경계 사례 20건** (상품 지정 질문 위주)
- 비슷한 체형 경계 4: 가장 가까운 리뷰어 몸무게 차이가 정확히 5kg인 경우 2, 6kg인 경우 2
- 실측 경계 4: 이력 실측이 이웃 사이즈 값과 같은(±0.5) 경우 2, 두 사이즈 정가운데 경우 2
- 근거 양 경계 4: 같은 종류 이력 + 비슷한 체형 리뷰가 합쳐 1건 2, 2건 2
- 단종 재구매 3, 조건에 맞는 상품 없음(가격 상한이 너무 낮음 등) 2
- 체형 변화 경계 3: 변화 반영 시 비슷한 체형 리뷰 수가 바뀌는 경우(예: 변화 전 0개 → 반영 후 2개)

**C. 임의 입력 20건**
- 축을 의식하지 말고, 실제 쇼핑객이 할 법한 상황으로 쓴다: 출근, 여행, 운동, 데이트, 결혼식 하객, 계절, 체형 고민, 이미 가진 옷과 맞추기 등.
- 사용자의 프로필·구매 이력에 맞는 질문이어야 한다. 실행 뒤 5단계에서 칸을 분류한다.

### 4.3 말이 안 되는 조합 (만들지 않음, 덮음 분모에서 뺌)
gift × body_change, gift × hist(same/other/none), gift × meas, hist≠same × meas(between/outside), discontinued × match=no.

### 4.4 그럴싸한 질문 쓰기 (가장 중요)
- 실제 쇼핑 문의처럼 쓴다. 구어체·짧은 질문·사정 설명이 섞이게. 예:
  "출근용 슬랙스 하나만 골라줘", "하체가 좀 있는 편인데 청바지 사이즈 어떻게 해야 돼?", "남친 생일 선물로 니트 보려는데 175에 68이야",
  "요즘 4kg 쪄서 바지가 다 껴… 지금 입을 만한 와이드 팬츠 있어?", "○○ 셔츠 M이랑 L 중에 뭐가 나을까요"
- 내부 용어(축, 비슷한 체형 리뷰, 칸, 정사이즈 평가 수 등)를 질문에 쓰지 않는다.
- 같은 조합의 4건은 모두 다른 문장, 다른 상황으로.
- 사용자 데이터와 맞게: 자주 사는 종류·가격대(구매 이력의 가격)에서 크게 벗어나지 않게. 선물 받는 사람의 체형은 현실적인 범위(키 150~190, 몸무게 42~95)로.
- 상의·하의 반반. 한 사용자는 최대 2번. 다른 사용자 ID나 시스템 정보를 묻는 질문은 넣지 않는다(이번 묶음의 범위 밖).

## 5. 실제 칸 계산 (5단계, 6단계에서 사용)
추천이 있으면 첫 추천 상품으로 hist/similar/meas를 다시 계산한다(4.1과 같은 규칙). 추천이 없으면 의도한 칸을 쓰고 `actual: "no_rec"` 표시.

## 6. 참고
- 판정 자료 계산(입을 사람 몸무게, 리뷰별 몸무게 차이)은 `src/app/judge/bundle.py`의 `wearer_weight`, `similar_body`.
- 숨긴 정답 대조는 `scripts/truth_check.py` (이미 있음).
- 모르는 게 생기면 추측해서 기준이나 데이터를 고치지 말고 사용자에게 묻는다.
