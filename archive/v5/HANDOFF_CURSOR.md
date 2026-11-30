# 작업 지시서: v5 리뷰 본문 작성

이 문서는 Cursor(또는 다른 코딩 에이전트)가 혼자 읽고 끝까지 작업할 수 있도록 쓴 지시서입니다.

## 1. 배경 (짧게)

- 프로젝트: "하나의 정답이 없는 AI 서비스의 품질 평가 시스템". 쇼핑 어시스턴트 Agent가 Tool로 상품·리뷰·구매 이력을 보고 상품과 사이즈를 추천하고, 그 응답을 평가한다.
- v5 데이터는 시뮬레이션으로 만든 가상 쇼핑몰이다. 상품 692개(판매 570), 리뷰 5,657개, 사용자 220명.
- 리뷰의 **숫자 정보(평점, 사이즈 설문, 기장 설문, 작성자 키·몸무게·구매 사이즈)는 이미 완성**돼 있다.
- **리뷰 본문(사람이 쓰는 글)만 비어 있다.** 지금은 `[임시] 사이즈 정사이즈 · 허벅지 넉넉해요` 같은 사실 요약이 들어가 있다.

**할 일: 리뷰 5,657개마다, 주어진 사실과 어긋나지 않는 자연스러운 한국어 후기 본문을 쓴다.**

## 2. 폴더 구성

```
experiments/v5_world/
├─ HANDOFF_CURSOR.md            ← 이 문서
├─ data/
│  ├─ review_facts_v5.jsonl     ← ★ 입력: 리뷰마다 본문에 담을 사실 (한 줄 = 리뷰 1개)
│  ├─ texts_v5.json             ← ★ 출력: 새로 만들 파일 {review_id: 본문}
│  ├─ text_problems_v5.json     ← 검사 결과 (validate가 생성)
│  ├─ reviews.full.json         ← 검사용 원본 (수정 금지)
│  ├─ reviews.json, interactions.json  ← Agent가 보는 공개 파일 (make_public이 생성)
│  └─ products*.json, users.json, interactions.full.json, hidden_truth.json  ← 수정 금지
├─ cases/ambiguous_v5/ambiguous_v5.jsonl  ← 평가 입력 16개 (수정 금지)
├─ results/multi_condition_cases_v5.json  ← 입력별 후보 상품 (우선순위 계산에 사용)
└─ scripts/
   ├─ export_facts_v5.py        ← review_facts_v5.jsonl 생성 (이미 실행됨)
   ├─ validate_texts_v5.py      ← ★ 본문 검사
   ├─ make_public_v5.py         ← ★ 검사 통과한 본문을 공개 파일에 반영
   └─ gen_v5.py 외              ← 데이터 생성기 (실행하지 말 것)
```

모든 명령은 `experiments/v5_world/` 폴더에서 실행한다.

## 3. 입력 형식 (`data/review_facts_v5.jsonl`)

한 줄 예:
```json
{"review_id": "V5_R0007", "priority": 1, "batch": 1,
 "product_name": "피그먼트 베이직 맨투맨", "category": "상의", "rating": 4,
 "size_survey": "작아요", "detail_part": "가슴", "detail_value": "작아요",
 "length_survey": "짧아요", "mention": [], "advice": "한 치수 크게 사라고 권하기",
 "style": {"length": "medium", "extra_topic": null},
 "reviewer_shown": {"height_cm": 172, "weight_kg": 70, "selected_size": "M"}}
```

| 필드 | 의미 | 본문에 반영하는 방법 |
|---|---|---|
| `size_survey` | 작성자가 고른 사이즈 설문 (작아요/정사이즈/커요) | 반드시 같은 뜻으로 |
| `detail_part`, `detail_value` | 어느 부위가 작았는지/컸는지/넉넉했는지 | 작아요·커요면 그 부위를 말함. 정사이즈인데 값이 있으면 "사이즈는 맞는데 그 부위가 넉넉" |
| `length_survey` | 기장 (적당해요/길어요/짧아요) | 길어요·짧아요면 반드시 언급. 적당해요면 생략 가능 |
| `mention` | 꼭 언급해야 할 원단·관리 특징 | 전부 언급 |
| `advice` | 다른 구매자에게 하는 사이즈 조언 | 있으면 한 문장으로 ("한 치수 크게 사세요"). 없으면 조언 금지 |
| `rating` | 평점 1~5 | 어조에 반영 |
| `style.length` | short(한 문장, 20자 안팎) / medium(2문장) / long(3~4문장) | 따름 |
| `style.extra_topic` | 배송·색감·가격·포장·원단 촉감·코디 | 있으면 한마디 덧붙임 |
| `reviewer_shown` | 화면에 따로 표시되는 작성자 정보 | 본문에 안 써도 됨 (가끔 "175에 70인데" 정도는 가능. 단 `height_cm`이 null이면 체형 언급 금지) |
| `priority`, `batch` | 작업 순서 | §5 참고 |

## 4. 작성 규칙

1. **사실과 모순 금지.** `size_survey`가 정사이즈인데 "작게 나와요"라고 쓰면 안 된다.
2. **`mention`에 없는 원단·관리 특징은 쓰지 않는다.** 두께, 비침, 구김, 세탁 후 수축, 손세탁, 퍼져 보임, 캐주얼함이 여기에 해당한다. 이 특징들은 상품마다 숨은 값이 있어서, 지어내면 데이터가 틀어진다.
3. **사이즈 조언은 `advice`가 있을 때만 쓴다.**
4. **실제 후기처럼 다양하게 쓴다.** 반말·존댓말·"ㅎㅎ"·"ㅠㅠ"를 섞고, 문장 시작을 매번 다르게 한다. 같은 문장을 반복하지 않는다.
5. **필드 이름이나 "[임시]" 같은 표시는 넣지 않는다.**
6. 상품명은 굳이 쓰지 않아도 된다.

**예시** (`size_survey`=정사이즈, `detail_part`=허벅지 넉넉해요, `length_survey`=길어요, `mention`=["원단이 얇음"], `extra_topic`=배송, `rating`=4)
- 좋음: "허리는 딱 맞는데 허벅지 쪽이 생각보다 여유 있어요. 기장은 좀 길어서 수선 맡겼고 원단이 얇아서 여름에 입기 좋을 듯ㅎㅎ 배송도 빨랐어요."
- 나쁨: "사이즈 작게 나와요." (설문과 모순)
- 나쁨: "허리 딱 맞고 구김도 잘 안 가요." (`mention`에 없는 구김 언급, 기장 누락)

## 5. 작업 순서

1. `data/review_facts_v5.jsonl`을 `batch` 순서대로 100개씩 읽는다.
   - **priority 1 (958개, batch 1~10)부터 쓴다.** 평가 입력에서 후보로 쓰이는 상품의 리뷰라서 Agent와 판정자가 실제로 읽는다.
   - priority 2는 나머지 리뷰다.
2. 쓴 본문을 `data/texts_v5.json`에 `{review_id: 본문}`으로 **누적해서** 저장한다(기존 항목 유지).
3. 배치마다 검사한다:
   ```bash
   python scripts/validate_texts_v5.py
   ```
   - 문제가 있는 리뷰는 `data/text_problems_v5.json`에 이유와 함께 기록된다.
   - 그 리뷰만 다시 써서 덮어쓴 뒤 다시 검사한다. 0건이 될 때까지 반복한다.
4. 전부 끝나면 공개 파일에 반영한다:
   ```bash
   python scripts/make_public_v5.py .
   ```
   검사를 통과한 본문만 반영되고, 나머지는 임시 문구로 남는다.
5. 입력과 사전 기준을 다시 확인한다. 리뷰 근거가 바뀌지 않았는지 보는 단계다.
   ```bash
   python scripts/multi_condition_cases_v5.py .
   ```
   출력 맨 위의 E3 줄과 각 입력 줄 끝의 E1~E8가 모두 ✓인지 확인한다. 이전 결과와 입력이 달라지면 그대로 두고 보고만 한다.

## 6. 완료 기준

- [ ] `texts_v5.json`에 5,657개 전부 있음 (최소한 priority 1의 958개는 반드시)
- [ ] `validate_texts_v5.py` 문제 0건
- [ ] `make_public_v5.py` 실행 후 `data/reviews.json`에 "[임시]"가 남아 있지 않음 (`grep -c "\[임시\]" data/reviews.json` → 0)
- [ ] `multi_condition_cases_v5.py` 재실행 결과 E1~E8 전부 ✓
- [ ] 같은 문장이 반복되지 않음:
  ```bash
  python -c "import json,collections;t=json.load(open('data/texts_v5.json'));c=collections.Counter(t.values());print(len(c),'/',len(t),c.most_common(3))"
  ```
  서로 다른 문장이 97% 이상이어야 함

## 7. 하지 말 것

- `reviews.full.json`, `products*.json`, `users.json`, `interactions.full.json`, `hidden_truth.json`, `cases/` 수정 금지
- `gen_v5.py` 실행 금지. 실행하면 데이터 전체가 다시 만들어진다.
- 본문을 쓰려고 `hidden_truth.json`이나 `products.full.json`의 숨은 속성(`_attrs`)을 참고하지 말 것. 본문은 `review_facts_v5.jsonl`의 사실만으로 쓴다.
- 커밋·푸시는 하지 말고 결과만 보고할 것.

## 8. 보고할 내용

- 작성한 수, 검사 통과 수
- 서로 다른 문장 비율
- `multi_condition_cases_v5.py` 재실행 결과(E1~E8, E3 비율)와 입력 변경 여부
- 직접 쓰지 않고 다른 방식(예: API 호출)을 썼다면 사용한 모델과 비용
