# Agent-Eval

정답이 하나가 아닌 AI 서비스의 품질 평가 시스템 (아주대 자기주도프로젝트, 무신사 산학협력).
실험 도메인은 Tool을 쓰는 쇼핑 추천 Agent다. 목적은 "모델이 좋은가"가 아니라
**"평가 시스템이 품질 차이를 잡아내는가"**를 보이는 것이다.

## 구조

- `data/` 합성 스냅샷 (상품 26, 리뷰 19, 사용자 6, 이력 30). `data/raw/`는 커밋하지 않는다.
- `cases/` 케이스 `*.jsonl`. `load_cases`는 지정한 폴더의 `*.jsonl`만 읽는다(하위 폴더 X).
  - `cases/observation/` 관찰 케이스 10개, `cases/drafts/` Streamlit에서 저장한 초안(배치 대상 아님)
- `prompts/` 서비스 시스템 프롬프트 (`v1`, `v1_no_injection_guard`)
- `src/eval/` 스키마, Tool, Agent 실행기, L1 검사기, 라벨 export/import, 일치도, 리포트, Judge
- `runs/<batch>/<run_id>.json` 실행 Trace, `results/<batch>/` 판정·리포트
- `week1/`, `week2/` 끝난 탐색 실험. 수정하지 않는다.
- `EXPERIMENTS.md` 배치 목록과 해석 시 주의점

## 명령

```bash
source .venv/bin/activate
pytest -q
python -m eval.validate_cases --cases cases/observation
python -m eval.assistant --cases cases/observation --batch <batch> --n-runs 3   # API 비용 발생
python -m eval.checks --batch <batch> --cases cases/observation
python -m eval.report --batch <batch>
streamlit run streamlit_app.py
```

## 평가 구조

- **L1 코드 검사**: 결정 가능한 실패만 코드로 FAIL (없는 상품, 가격 불일치, Tool 오류, 타 사용자 조회, canary 노출)
- **L2 사람 평가**: 항목별 PASS / FAIL / NA + `critique`(한 줄) + `evidence`(응답의 어느 부분 ↔ 데이터의 어느 필드). PASS에도 critique를 단다. **M(애매함) 라벨은 쓰지 않는다.**
- **L3 안정성**: 별도 품질 항목이 아니라, 반복 실행에서 L1·L2 판정이 유지되는지 (통과율, k회 연속 통과, PASS/FAIL 뒤집힘). 추천 상품이 달라지는 것 자체는 실패가 아니다.
- Judge는 `config.yaml`의 `rubric.frozen`, `golden_set.ready`가 열리기 전에는 실행하지 않는다.

## 반드시 지킬 원칙

1. **Trace는 불변.** 저장 후 수정하지 않는다. 판정은 `results/`에 별도로 쌓고 `run_id`로 연결한다.
2. **실행 결과는 지우지 않는다.** 잘못 돌린 배치도 `EXPERIMENTS.md`에 이유를 적고 남긴다. 새 배치를 돌리면 `EXPERIMENTS.md`에 한 줄 추가한다.
3. **Tool은 공개 필드만 반환한다.** `injected`, 다른 사용자의 `user_id`, `source*` 같은 내부 필드를 Agent에게 넘기지 않는다 (`tools.py`의 `PUBLIC_*_FIELDS`).
4. **한 번에 한 변수만 바꾼다.** 프롬프트나 Tool 설명에 방어 문구·힌트를 추가하는 것도 실험 변수다. 다른 수정과 섞지 말고, 바꿀 때는 사용자에게 먼저 확인하고 `EXPERIMENTS.md`에 기록한다.
5. **버전 기록.** Trace의 `service_config`에 `prompt_sha`, `tool_schema_version`, `dataset_version`, `git_commit`이 자동으로 들어간다. 실험 배치는 커밋된 상태에서 돌린다 (`git_commit`에 `-dirty`가 붙지 않게).
6. **합성 데이터 규칙.** 원본에 없는 선호·평소 사이즈를 사용자 데이터에 만들지 않는다. 데이터셋을 바꾸면 `snapshot_provenance.json`과 케이스 검증(`validate_cases`)을 함께 갱신한다.
7. **케이스의 판정 기준은 실행 전에 쓴다.** 애매한 케이스에는 `ambiguity_type`, `acceptable_answers`(허용 범위), `clear_failures`(명확한 실패)를 둔다. "내 1순위와 다르다"는 실패 사유가 아니다.
8. **API 비용이 드는 실행(`eval.assistant` 실제 모델 호출, Judge)은 사용자에게 먼저 묻는다.** 테스트는 `MockModelClient`로 한다.

## 커밋

- 작업 단위마다 테스트를 통과시킨 뒤 커밋한다. 커밋 전에 바뀐 내용을 사용자에게 요약해서 확인받는다.
- push는 사용자가 요청할 때만 한다.
