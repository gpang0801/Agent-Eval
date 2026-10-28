# Adapters: external public datasets → normalized JSON for the assistant

## 기본: Raw 전체 사용

로컬 테스트는 subset snapshot이 아니라 `data/raw/`의 **전체 dump**를 정규화해 씁니다.

```bash
python data/adapters/build_snapshot.py          # FULL RTR + ModCloth → data/full/
python -m eval.validate_cases --cases cases/
```

`config.yaml`의 `data.*`는 `data/full/*.json`을 가리킵니다.

| Source | Full 가능? | 비고 |
|--------|------------|------|
| RentTheRunway | ✅ | `data/raw/renttherunway_final_data.json.gz` 전체 변환 |
| ModCloth | ✅ | `data/raw/modcloth_final_data.json` 전체 변환 |
| Amazon Fashion | △ | dump가 수 GB라 in-memory DataStore에 전부 로드 불가. `--with-amazon`이면 stream subset만 |
| H&M | ⏳ | Kaggle 인증 필요 |

## 옵션

```bash
# Amazon stream subset까지 합치기
python data/adapters/build_snapshot.py --with-amazon

# 예전처럼 작은 subset만 (data/*.json)
python data/adapters/build_snapshot.py --subset --with-amazon
```

출처 간 사용자/상품 교차결합은 하지 않습니다.
