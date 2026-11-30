# 작업 지시서: v5 평가 입력 실행 (파일럿 배치 amb_v5_d1)

이 문서는 Cursor(또는 다른 코딩 에이전트)가 혼자 읽고 끝까지 작업할 수 있도록 쓴 지시서입니다.

## 1. 배경 (짧게)

- 프로젝트: "하나의 정답이 없는 AI 서비스의 품질 평가 시스템". 쇼핑 어시스턴트 Agent가 Tool로 상품·리뷰·구매 이력을 보고 상품과 사이즈를 추천하고, 그 응답을 평가한다.
- v5 데이터(상품 692개, 리뷰 5,657개, 사용자 220명)와 평가 입력 16개(AMB-01~13, CTRL-01~03)는 완성돼 있다. 입력은 조건이 여러 개인 검색형 질문이고, 데이터 안의 근거끼리 충돌한다.
- **할 일: 입력 16개를 Agent에 입력마다 5번씩(총 80회) 실행하고, 코드 검사(L1)·요약·판정 시트용 데이터를 만든 뒤 결과를 보고한다.**
- 판정(T/F)은 사람이 한다. 이 작업은 실행과 정리까지만 한다.

## 2. 폴더 구성

```
experiments/v5_world/
├─ HANDOFF_RUN.md              ← 이 문서
├─ data/                       ← v5 데이터 (수정 금지)
├─ cases/ambiguous_v5/ambiguous_v5.jsonl   ← 평가 입력 16개 (수정 금지)
├─ results/multi_condition_cases_v5.json   ← 입력별 후보 상품 (판정 시트가 사용)
└─ run/                        ← ★ 실행 폴더. 모든 명령은 여기서 실행
   ├─ config.yaml              ← 모델 claude-haiku-4-5, 데이터는 ../data 를 읽음
   ├─ prompts/service_v1.md    ← Agent 시스템 프롬프트 (수정 금지)
   ├─ src/eval/                ← Agent·Tool·L1 검사 코드 (v5용으로 수정된 사본)
   ├─ runner/run_batch.py      ← ★ 실행기 (프롬프트 캐싱, 이어서 실행, 결제 오류 시 자동 중단)
   ├─ runner/usage_v5.py       ← 토큰·비용 집계
   └─ sheet/build_v5.py        ← 판정 시트 데이터 생성 (숨은 정답은 읽지 않음)
```

`run/src`는 레포 루트의 `src/`와 별개인 사본이다. 레포 루트의 `src/`는 건드리지 않는다.

## 3. 준비

1. API 키: 레포 루트(`Agent-Eval/.env`)에 `ANTHROPIC_API_KEY=...`가 있어야 한다. 실행기가 실행 폴더부터 위로 올라가며 가장 가까운 `.env`를 읽는다.
   - **키 값을 출력하거나 로그·문서에 쓰지 않는다.** `.env`는 `.gitignore`에 이미 있다.
2. 크레딧: 예상 비용은 §6을 참고한다. 잔액이 부족하면 실행기가 `STOPPED ... billing/auth error`를 출력하고 멈춘다.
3. 파이썬 환경: 레포의 기존 가상환경을 쓴다. `pydantic`, `pyyaml`이 필요하다.
   ```bash
   cd experiments/v5_world/run
   python -c "import pydantic, yaml; print('ok')"
   ```
   실패하면 `pip install -r ../../../requirements.txt` 를 실행한다.
4. 환경 변수 `ANTHROPIC_MODEL`이 설정돼 있으면 해제한다(`unset ANTHROPIC_MODEL`). 설정이 없으면 config 기본값 `claude-haiku-4-5`가 쓰인다.

## 4. 실행 순서

모든 명령은 `experiments/v5_world/run`에서 실행한다. 배치 이름은 `amb_v5_d1`로 고정한다.

### 4-1. 파일럿: 입력마다 1번 (16회)

```bash
COMMIT=$(git rev-parse --short HEAD)
python runner/run_batch.py . ../cases/ambiguous_v5 amb_v5_d1 1 $COMMIT
python runner/usage_v5.py amb_v5_d1
```

다음을 확인한다. 하나라도 어긋나면 **4-2로 넘어가지 말고 멈춰서 보고한다.**

- [ ] 16줄 모두 `final_answer`로 끝나고 `err=` 뒤가 비어 있음
- [ ] 모든 줄에서 `recs=[...]`가 비어 있지 않음
- [ ] `usage_v5.py`의 회당 비용이 $0.06 이하

### 4-2. 본 실행: 입력마다 5번 (나머지 64회)

같은 명령에서 횟수만 5로 바꾼다. 이미 끝난 1번째 실행은 건너뛰고 2~5번째만 실행한다.

```bash
python runner/run_batch.py . ../cases/ambiguous_v5 amb_v5_d1 5 $COMMIT
python runner/usage_v5.py amb_v5_d1
```

- 도중에 `STOPPED`가 나오면(크레딧 부족, 네트워크 등) 원인을 해결하고 **같은 명령을 다시 실행**한다. 끝난 실행은 유지되고 빈 곳만 채워진다.
- 오류로 끝난 실행은 자동으로 `runs/amb_v5_d1_failed/`로 옮겨진다. 다시 실행해도 같은 실행이 계속 실패하면 두 번까지만 다시 시도하고 보고한다.
- 최종적으로 `runs/amb_v5_d1/`에 파일 80개가 있어야 한다.
  ```bash
  ls runs/amb_v5_d1 | wc -l
  ```

### 4-3. 코드 검사(L1)와 요약

```bash
PYTHONPATH=src python -m eval.checks --batch amb_v5_d1
PYTHONPATH=src python -m eval.summary --batch amb_v5_d1
```

결과: `results/amb_v5_d1/code_verdicts.jsonl`, `results/amb_v5_d1/summary.json`

### 4-4. 판정 시트 데이터

```bash
python sheet/build_v5.py amb_v5_d1
```

결과: `sheet/data_v5_amb_v5_d1.json`. 출력되는 `groups` 줄에 16개 입력이 모두 있고 입력마다 실행 5개인지 확인한다. 그 아래에 나오는 "Tool 결과에 없는 금액/평점" 줄은 오류가 아니라 판정자에게 보여 줄 사실이므로 그대로 보고에 옮긴다.

판정 시트 웹 페이지는 이 JSON으로 Claude가 따로 만든다. Cursor는 페이지를 만들지 않는다.

## 5. 하지 말 것

- `data/`, `cases/`, `results/multi_condition_cases_v5.json`, `run/prompts/`, `run/config.yaml`의 모델·온도 수정 금지
- Agent 프롬프트나 Tool 코드를 "결과가 좋아지게" 고치지 않는다. 실행이 코드 오류로 막힐 때만 최소한으로 고치고, 고친 내용을 보고한다.
- `data/hidden_truth.json`, `products.full.json`, `reviews.full.json`, `interactions.full.json`을 열거나 결과 정리에 쓰지 않는다. 정답이 판정자 쪽에 새어 나가면 실험이 무효가 된다.
- 결과를 보고 좋다/나쁘다 판정하지 않는다. 사실만 보고한다.
- API 키 출력 금지. 커밋·푸시 금지.

## 6. 예상 비용

- Haiku 4.5(입력 $1, 출력 $5 / 100만 토큰) + 프롬프트 캐싱 기준 회당 약 $0.02~0.04로 예상한다. 80회면 약 $2~3.
- 파일럿 16회 뒤 `usage_v5.py`가 출력하는 실제 회당 비용으로 80회 비용을 다시 계산해 보고에 적는다.

## 7. 완료 기준

- [ ] `runs/amb_v5_d1/` 80개, 모두 `final_answer`, 오류 0 (실패가 남으면 개수와 이유 보고)
- [ ] `results/amb_v5_d1/code_verdicts.jsonl` 80줄
- [ ] `results/amb_v5_d1/summary.json` 생성
- [ ] `sheet/data_v5_amb_v5_d1.json` 생성, 입력 16개 × 실행 5개, 입력마다 판정 표본 2개(`sample.in = true`)

## 8. 보고할 내용

1. 실행 수, 종료 상태별 개수, 실패 수와 이유, 다시 실행한 횟수
2. `usage_v5.py` 출력 그대로 (토큰, 총비용, 회당 비용)
3. L1 항목별 FAIL 개수 (`code_verdicts.jsonl`에서 `item_id`별 집계)
4. 입력별로 5번 중 서로 다른 추천 상품 수 (예: `AMB-01: 3종`)
5. `build_v5.py` 출력의 금액/평점 불일치 줄
6. 실행 중 고친 코드가 있다면 파일과 이유
