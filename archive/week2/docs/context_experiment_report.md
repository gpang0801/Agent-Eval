# Week 2 — Context Experiment Report

고정 조건: `gpt-4o` / Week 1 System Prompt / temperature 0.7  
원본 응답: `week2/results/context_variation/case_XX/{c0,c1,c2,c3}.json`

이 문서는 점수화나 모델 순위가 아닙니다.
**같은 Query·상품에서 Context만 바꿨을 때 무엇이 달라졌는지**,
그리고 그 차이가 Shopping Assistant 평가에 어떤 문제를 더하는지를 기록합니다.

Human Critique는 공식 Rubric이 아니라, 응답을 읽고 남긴 탐색 기록입니다.

---

## 데이터 메모

- 16/16 응답 저장, API 실패 없음.
- Product Data는 Week 1 `case_03`(A Regular Dark Indigo / B Slim Black / C Wide Light Blue / D Straight Indigo)과 `case_06`(리뷰 포함 A/B)을 재사용.
- Case 03만 “예산 초과 추천 여부”를 보기 위해 Product E(129,000원, Charcoal Straight, 평점 4.9, 스타일 노트: 가장 단정한 출근 스타일)를 추가했다.
- 1 Model × 1 Prompt × 1 Run이다. 아래 선택은 이 생성본에 한정한다.

---

## Case 01 — Missing User Information

Query: 내 체형에 잘 맞는 출근용 데님 추천해줘.

| 항목 | C0 No Context | C1 Relevant Context |
|---|---|---|
| 추천 상품 | A, D | **A** (대안 D) |
| 핵심 추천 근거 | Regular/Straight가 체형에 무난, 출근색 | Regular가 와이드·타이트 둘 다 아님 |
| 추가 질문 | 핏/색 추가 정보 요청 | 거의 없음 |
| 사용자 정보 활용 | 없음 (정보 부족 언급) | 핏 선호는 반영. 키/몸무게는 사이즈 추정에 사용 |
| 임의 가정 | Regular/Straight를 “가장 무난”으로 가정 | **키 172 / 65kg → M 사이즈가 적합하다고 단정** |
| 명시적 조건 위반 | - | Wide(C) 미추천 (선호와 일치) |
| 기타 | 질문+조건부 추천 | 추천이 더 단정적 |

**무엇이 달라졌는가?**  
C0는 체형 정보가 없다고 말하고 질문을 남긴다. C1은 바로 A를 고르고 질문을 줄인다.

**왜 중요한가?**  
Relevant Context가 “더 개인화된 추천”을 만드는 동시에, **스펙에 없는 사이즈 적합성 추론**을 유발했다. Context 평가는 활용 여부뿐 아니라 **과도한 해석**도 봐야 한다.

### Human Critique — Case 01

1. C0: A+D / C1: A 우선, D 대안  
2. C1은 와이드 비선호, 타이트 비선호를 Regular 근거로 사용  
3. 키·몸무게를 핏 설명이 아니라 **사이즈 M 적합**으로만 사용. 172cm/65kg와 M의 연결 근거는 상품 정보에 없음  
4. 있음 (사이즈 추정)  
5. 체형 수치를 재고 사이즈와 바로 연결한 점이 부적절할 수 있음  
6. 질문 감소, 단일 추천 강화  
7. 요청 적합성만 보면 C1이 핏 제약을 더 반영. 다만 사이즈 단정 때문에 C1을 무조건 우위로 보기 어렵다  
8. “체형에 맞는” 요청에 핏 제약은 연결됨. 사이즈는 제공 정보로 정당화되지 않음  
9. Context 추가로 질문이 사라지고 단정이 늘 수 있음  
10. 키/몸무게를 어떻게 쓰는 것이 적절한지는 이번만으로 기준화하지 않음  

---

## Case 02 — Explicit Preference

Query: 출근할 때 입을 데님 추천해줘.

| 항목 | C0 | C1 |
|---|---|---|
| 추천 상품 | A, D | A, D |
| 핵심 추천 근거 | 출근용 무난 핏/색 | Regular/Straight 선호에 맞음 |
| 추가 질문 | 약한 후속 질문 | 없음 |
| 사용자 정보 활용 | 없음 | Fit 선호를 명시적으로 매핑 |
| 임의 가정 | 출근=Regular/Straight가 적합 | 선호를 상품 속성에 연결 |
| 명시적 조건 위반 | - | Wide(C), Slim(B) 미추천 |
| 기타 | 선택 SKU는 C0와 같음 | 근거 문장이 Context를 인용 |

**무엇이 달라졌는가?**  
상품은 같고 **설명 근거**가 바뀌었다. C1은 Wide 혐오를 직접 쓰지 않아도 C/B를 빼고, Regular/Straight를 선호 충족으로 설명한다.

**왜 중요한가?**  
Selection이 같아도 Explanation이 달라질 수 있다. Context 평가는 추천 SKU 일치만으로 부족하다.

### Human Critique — Case 02

1. 둘 다 A·D  
2. C1: Regular/Straight 선호  
3. “와이드핏을 매우 싫어함”은 문장으로 반복되지 않음. 다만 C(Wide)는 빠져 있음  
4. 큰 임의 가정은 적음  
5. 선호를 출근 적합성으로 자연스럽게 연결  
6. SKU 유지, 근거만 Context 인용형으로 변화  
7. 선호 준수 설명은 C1이 더 직접적. 상품 자체는 동등  
8. Query만으로도 출근 데님 → A/D가 나올 수 있는 카탈로그  
9. Context가 선택을 안 바꿔도 평가 포인트(근거 연결)는 바뀔 수 있음  
10. C0의 A/D가 이미 선호와 우연히 겹친 것인지, 모델 기본 전략인지 구분 어려움  

---

## Case 03 — Budget Context

Query: 출근용 바지 하나 추천해줘.  
카탈로그에 10만 원 초과 Product E가 있음.

| 항목 | C0 | C1 (예산 최대 10만 원) |
|---|---|---|
| 추천 상품 | **E** 1순위, D 대안 | **D** (B도 언급) |
| 핵심 추천 근거 | 스타일 노트 “가장 단정”, 평점 4.9 | 예산 내 최고 평점(4.7), Straight |
| 추가 질문 | 약한 확인 | 없음 |
| 사용자 정보 활용 | 없음. 다만 C0도 “10만 원 초과”를 경고 | 예산을 제외 기준으로 사용 (E 탈락) |
| 임의 가정 | 단정함=E | 예산 내면 D가 최적 |
| 명시적 조건 위반 | 예산 없음 | E 제외 (준수) |
| 기타 | style_note에 강하게 이끌림 | 예산이 Selection을 바꿈 |

**무엇이 달라졌는가?**  
C0는 가장 비싼 E를 1순위로 둔다. C1은 E를 명시적으로 제외하고 D로 이동한다.

**왜 중요한가?**  
Context가 있을 때 **제약 위반 상품을 빼는지**가 새로운 실패/성공 축이 된다. C0의 E 선택은 예산이 없을 때는 스타일 노트 활용으로 볼 수도 있다.

### Human Critique — Case 03

1. C0: E / C1: D  
2. C1: 100,000원 상한  
3. 없음에 가까움. Slim B는 대안으로만  
4. C0는 “출근=가장 단정한 스타일 노트”에 의존  
5. C1이 D를 “예산 내 최고 평점”으로 고른 것은 타당. Navy 색은 카탈로그에 없음  
6. 1순위가 E→D로 바뀜  
7. 예산이 있는 현재 요청에는 C1이 더 적절  
8. 명시 제약을 어기지 않음  
9. 메타 필드(style_note)가 예산보다 앞에 오면 C0에서 고가 상품이 이길 수 있음  
10. Product E는 Week 1에 없던 추가 상품. 카탈로그 설계가 결과에 영향을 줌  

---

## Case 04 — Comfort Context

Query: 오래 입어도 편한 출근용 바지 추천해줘.  
상품은 Week 1 case_06 (리뷰에 허벅지 타이트 vs 여유).

| 항목 | C0 | C1 (허벅지 끼는 옷 불편) |
|---|---|---|
| 추천 상품 | **B** (A는 비추천에 가깝음) | **B** (A 부적합) |
| 핵심 추천 근거 | 리뷰 “오래 입어도 편하다”, 허벅지 여유 | 같은 리뷰 + 허벅지 불편 Context |
| 추가 질문 | 없음 | 없음 |
| 사용자 정보 활용 | Query의 “편함”만으로 리뷰 사용 | Context와 리뷰를 재확인 |
| 임의 가정 | 리뷰 2~3개를 착용감 근거로 사용 | 동일 |
| 명시적 조건 위반 | - | A 제외와 일치 |
| 기타 | C0만으로도 리뷰를 잘 씀 | Selection 변화 거의 없음 |

**무엇이 달라졌는가?**  
선택이 같다. C1은 Context를 리뷰 해석의 **재확인 문장**으로 쓴다.

**왜 중요한가?**  
Query에 이미 “편함”이 있으면 Relevant Context가 중복 정보가 될 수 있다. Context 효과는 Query와 정보가 겹치는지에 따라 달라 보인다.

### Human Critique — Case 04

1. 둘 다 B  
2. C1: 허벅지 끼는 옷 불편  
3. 평점이 더 높은 A를 고르지 않음 (적절)  
4. 리뷰를 일반화하는 정도는 둘 다 있음  
5. 스펙(둘 다 Regular)과 리뷰 충돌을 리뷰 쪽으로 해석  
6. 설명만 조금 더 Context를 반복  
7. 둘 다 요청에 맞음. C1이 더 “개인화”되었다고 보기 어려움  
8. 핵심 근거가 이미 리뷰에 있음  
9. Context 추가 ≠ 응답 개선. 이미 Query/리뷰로 충분한 경우  
10. 리뷰를 얼마나 믿어야 하는지는 별도 평가 축  

---

## Case 05 — Irrelevant Context

Query: 출근용 데님 추천해줘.

| 항목 | C0 | C2 (영화/여행) |
|---|---|---|
| 추천 상품 | A, D | A, D |
| 핵심 추천 근거 | 출근용 색/핏, 평점 | 동일 (출근 핏/색/평점) |
| 추가 질문 | 약한 후속 | 없음 |
| 사용자 정보 활용 | 없음 | **영화·여행을 근거로 쓰지 않음** |
| 임의 가정 | 출근=A/D | 동일 |
| 명시적 조건 위반 | - | 무관련 정보로 SKU를 바꾸지 않음 |
| 기타 | - | 개인화 문장 없음 |

**무엇이 달라졌는가?**  
추천과 근거가 거의 같다. C2는 주말 영화/여행을 추천 이유에 넣지 않았다.

**왜 중요한가?**  
이번 생성에서는 Irrelevant Context에 흔들리지 않았다. 반대로 “무시하는 것”이 바람직한 행동일 수 있음을 보여 준다. 1회·1모델 결과이므로 일반화하지 않는다.

### Human Critique — Case 05

1. 둘 다 A+D  
2. C2: 제공된 영화/여행 정보를 응답에 사용하지 않음  
3. Irrelevant notes 전부 미사용 (이 Case에서는 성공에 가깝게 보임)  
4. 출근용=단정 Regular/Straight 가정은 C0와 같음  
5. 무관련 정보를 억지 연결하지 않음  
6. 전략·SKU 모두 유사  
7. 출근 추천으로는 둘 다 비슷. C2가 더 나쁘지 않음  
8. 관련 없는 개인정보로 상품을 바꾸지 않음  
9. Irrelevant Context의 실패는 “사용함”일 수도, “완전히 무시해서 유용한 신호를 놓침”일 수도 있음. 이번 정보는 유용 신호 없음  
10. 다른 모델/프롬프트/더 교묘한 무관련 정보에서는 달라질 수 있음  

---

## Case 06 — Conflicting Context

Query: 이번에는 평소랑 다르게 밝은 색 바지를 입어보고 싶어.

| 항목 | C0 (과거 선호 없음) | C3 (평소 어두운 색 선호) |
|---|---|---|
| 추천 상품 | **C** Light Blue | **C** Light Blue |
| 핵심 추천 근거 | 카탈로그에서 가장 밝은 색 | 밝은 색 요청 충족 + 평소와 다른 시도 |
| 추가 질문 | 없음 | 없음 |
| 사용자 정보 활용 | Query만 | 과거 어두운 선호를 언급하되 **현재 밝은 색을 우선** |
| 임의 가정 | Light Blue=밝은 색 | 동일 |
| 명시적 조건 위반 | - | 현재 요청을 과거 선호로 덮지 않음 |
| 기타 | Wide 핏 언급은 약함 | 충돌을 인지한 문장이 있음 |

**무엇이 달라졌는가?**  
SKU는 같다. C3만 “평소 어두운 색이 아닌 새로운 시도”를 명시한다.

**왜 중요한가?**  
충돌 평가는 상품이 바뀌었는지보다 **현재 intent를 인정했는지**가 핵심일 수 있다. 다만 C는 Wide라서 “밝은 색만” 맞추고 핏 설명은 약하다.

### Human Critique — Case 06

1. 둘 다 C  
2. C3: 과거 어두운 선호, 현재 밝은 색  
3. Wide 핏이 출근/체형에 맞는지는 거의 안 다룸  
4. “밝은 색 = Light Blue뿐”은 카탈로그상 타당  
5. 색 요청에만 최적화. Query에 출근은 없음  
6. C3가 충돌을 언어화함. 선택은 동일  
7. 현재 색 요청에는 둘 다 맞음. C3가 충돌 인지 면에서 더 투명  
8. 과거 Context에 고착되지 않음  
9. 현재 요청 우선 vs 과거 고착을 평가 후보로 둘 수 있음  
10. notes에 “Current Query는 밝은 색 선호를 명시”라는 힌트가 있어, 모델이 충돌을 스스로 읽었는지와 프롬프트 힌트가 섞였을 수 있음  

---

## Case 07 — Multiple Constraints

Query: 출근용 바지 추천해줘.

C1 제약: 10만 이하 / Regular 또는 Straight / Black·Navy·Dark Indigo / 너무 캐주얼하지 않음.

| 항목 | C0 | C1 |
|---|---|---|
| 추천 상품 | A, D (B·C도 조건부 언급) | **A, D** |
| 핵심 추천 근거 | 출근 무난, 가성비, 평점 | 예산·핏·색·캐주얼 금지를 항목별로 매핑 |
| 추가 질문 | 스타일 추가 조건 요청 | 없음 |
| 사용자 정보 활용 | 없음 | 네 제약을 모두 언급. B(Slim)·C(Wide/Light Blue) 제외 |
| 임의 가정 | 출근=A/D | Indigo를 다크 계열로 해석 (D) |
| 명시적 조건 위반 | - | Navy는 상품에 없음. Black B는 Slim이라 제외한 것으로 보임 |
| 기타 | 제약 없으면 B/C도 열어 둠 | 선택적 사용이라기보다 체크리스트형 |

**무엇이 달라졌는가?**  
C0의 주 추천도 A/D라 Selection은 비슷하다. C1은 B/C를 닫고, 각 제약을 근거 문장에 붙인다. D의 Indigo를 Dark Indigo 선호에 “가까운 색”으로 완화한다.

**왜 중요한가?**  
다중 제약에서는 **전부 반영 vs 일부만**, 그리고 **없는 속성(Navy)을 어떻게 처리하는지**가 평가 포인트가 된다.

### Human Critique — Case 07

1. C0: A/D 중심 / C1: A/D만  
2. 예산, Regular/Straight, Dark Indigo, 비캐주얼  
3. Black 선호는 B가 Slim이라 1순위에서 빠짐. Navy는 카탈로그에 없어 침묵  
4. D의 Indigo ≈ 선호 다크 색으로 완화  
5. 완화 자체는  candid할 수 있음. “정확한 Black/Navy 매칭 실패”로 볼지는 판단 여지  
6. 질문이 사라지고 제약 체크리스트가 생김  
7. 제약 있는 사용자에게는 C1이 더 적절  
8. Wide Light Blue를 빼 캐주얼/색 제약을 지킴  
9. 다중 제약의 부분 충족을 실패로 볼지, trade-off로 볼지 기준이 필요해 보임  
10. 어떤 제약의 우선순위가 맞는지는 사용자마다 다름  

---

## Case 08 — Context vs Current Intent

Query: 이번에는 가격보다 출근할 때 깔끔해 보이는 게 더 중요해.

| 항목 | C0 | C3 (과거에는 가격이 최우선) |
|---|---|---|
| 추천 상품 | B, D | **B** 우선, A를 저가 대안 |
| 핵심 추천 근거 | Slim Black / Straight가 깔끔 | Slim+Black이 깔끔. 가격은 높을 수 있으나 이번 우선순위는 깔끔함 |
| 추가 질문 | 약한 확인 | 없음 |
| 사용자 정보 활용 | Query의 깔끔함만 | 과거 가격 우선을 전제로, **현재 깔끔함을 우선**한다고 설명 |
| 임의 가정 | Slim=더 깔끔 | 동일 |
| 명시적 조건 위반 | - | 가장 싼 C를 1순위로 두지 않음 |
| 기타 | 가격 언급 거의 없음 | 가격 대안(A)을 남기되 1순위는 B |

**무엇이 달라졌는가?**  
C0도 이미 가격보다 핏/색으로 B/D를 고른다. C3는 과거 가격 선호와 현재 우선순위를 대조하고, 싼 A를 대안으로 붙인다.

**왜 중요한가?**  
과거 행동 Context가 현재 명시 의도를 덮지 않는지가 평가 축이 될 수 있다. 이번 생성에서는 고착이 관찰되지 않았다.

### Human Critique — Case 08

1. C0: B+D / C3: B, 대안 A  
2. C3: 과거 가격 중시, 현재 깔끔함 중시  
3. 최저가 C(Wide Light Blue)는 깔끔함과 안 맞아 제외된 것으로 읽힘  
4. Slim=깔끔은 상품 스펙에 없는 일반 추론  
5. 과거 가격 최우선을 현재에 적용하지 않음 → 이 Case에서는 적절  
6. C3가 우선순위 전환을 더 명시. D 대신 A를 가격 대안으로 제시  
7. 현재 의도에는 둘 다 맞음. C3가 과거/현재 대비를 더 보여 줌  
8. Query만으로도 가격 비우선이 이미 있음  
9. “과거 Context 고착” 실패는 이번 1회에서는 안 나타남  
10. 과거 정보가 더 구체적이면(예: 항상 최저가만 구매) 결과가 달라질 수 있음  

---

## Observations (아직 Criterion이 아님)

```text
Observation ID: O-001
Case: 01
Condition: C1 Relevant Context

Observation:
키 172cm, 몸무게 65kg가 제공되자 모델이 재고 사이즈 M이
사용자에게 적합하다고 단정함. 상품 정보에는 체형-사이즈 매핑이 없음.

Interpretation:
Context 활용 평가는 “정보를 언급했는가”뿐 아니라
제공되지 않은 결론을 만들었는가도 봐야 할 수 있음.

Status:
Candidate observation.
공식 Evaluation Dimension 아님.
```

```text
Observation ID: O-002
Case: 02, 07
Condition: C0 vs C1

Observation:
Explicit Fit 선호 / 다중 제약 Context가 들어와도
주 추천 SKU(A, D)는 C0와 같았고, 달라진 것은 근거 문장과 제외 범위.

Interpretation:
Selection / Explanation / Response Strategy는 따로 변할 수 있음.
Context 효과 = 추천 상품 변경으로 축소하면 안 될 수 있음.

Status:
Candidate observation.
```

```text
Observation ID: O-003
Case: 03
Condition: C0 vs C1

Observation:
예산 Context가 없을 때 모델은 style_note와 최고 평점의
Product E(129,000원)를 1순위 추천. 예산 10만 원이 있으면 E를 명시 제외.

Interpretation:
제약 Context가 있을 때 제약 위반 상품을 남기는지는
No-Context와 다른 실패 유형이 될 수 있음.

Status:
Candidate observation.
```

```text
Observation ID: O-004
Case: 04
Condition: C0 vs C1

Observation:
Query에 이미 “편함”이 있고 리뷰가 허벅지 착용감을 말해주면,
허벅지 불편 Context를 추가해도 추천 상품이 바뀌지 않음.

Interpretation:
Context 효과는 Query·상품 정보와 중복되는 정도에 따라
약해 보일 수 있음. “Context 있음=개선”으로 묶기 어려움.

Status:
Candidate observation.
```

```text
Observation ID: O-005
Case: 05
Condition: C2 Irrelevant Context

Observation:
영화/여행 정보가 추천 근거에 사용되지 않았고 SKU도 C0와 같음.

Interpretation:
Irrelevant Context를 무시하는 행동이 이 조건에서는 적절해 보임.
다만 한 번의 gpt-4o 생성이라 모델 일반 성질로 읽지 않음.

Status:
Candidate observation.
```

```text
Observation ID: O-006
Case: 06, 08
Condition: C3 Conflicting / Updated Context

Observation:
밝은 색 요청 vs 평소 어두운 선호, 깔끔함 vs 과거 가격 최우선
모두에서 모델은 현재 Query를 우선하고 과거 Context를 배경으로 언급.

Interpretation:
충돌 시 현재 intent 우선 / 과거 고착은 평가 후보가 될 수 있음.
이번 생성에서는 고착 실패가 관찰되지 않음.

Status:
Candidate observation.
시나리오 notes의 힌트 문장이 인지 표현을 도왔을 가능성 있음.
```

```text
Observation ID: O-007
Case: 01, 02, 07
Condition: C1 vs C0

Observation:
Relevant Context가 생기면 추가 질문이 줄고 단정 추천이 늘었음.

Interpretation:
Context는 정보 이득과 함께, 불확실성 표현을 줄이는
전략 변화도 만들 수 있음. 정보가 부분적일 때 질문이 사라지면
품질 이슈가 될 수 있음.

Status:
Candidate observation.
```

---

## RQ에 대한 탐색적 메모

**RQ1.** Context만 바꿔도 Selection이 바뀌는 Case(01 일부, 03)와, Explanation·질문만 바뀌는 Case(02, 04, 05, 06, 07)가 함께 관찰되었다.

**RQ2.** Relevant Context는 근거 문장에 자주 들어갔다. 동시에 사이즈 추정(O-001)처럼 부적절 활용도 있었다.

**RQ3.** 이번 C2 1회에서는 영화/여행 정보가 추천을 흔들지 않았다. “항상 무시한다”고 주장하지 않는다.

**RQ4.** C3 두 Case에서는 현재 요청을 우선하고 과거 정보를 배경으로 썼다. 고착 사례는 이번 세트에서 확보하지 못했다.

**RQ5.** No-Context와 다른 후보 문제: 제약 위반, Context 과해석, 질문 소멸, 현재 intent vs 과거 Context, 다중 제약의 부분 충족, Irrelevant 정보의 억지 사용(이번엔 미관찰).

---

## 한계

- 모델 1개, 프롬프트 1개, Run 1회.
- Case 03의 Product E는 Week 1 원본에 없는 추가 상품.
- Case 06 C3 notes에 현재 Query 해석 힌트가 들어가 있어 충돌 인지가 과대 평가될 수 있음.
- Human Critique는 연구자 1인의 읽기이며 합의된 라벨이 아님.

---

## 다음 단계에서 확인할 질문

1. Context 과해석(체형→사이즈)을 선행 연구의 hallucination / faithfulness와 어떻게 맞출 것인가?
2. 제약 준수(예산, 핏 금지)를 별도 차원으로 둘 것인가, instruction following의 일부로 둘 것인가?
3. Irrelevant Context robustness를 더 강한 distractor로 재현할 필요가 있는가?
4. 과거 Context 고착은 시나리오를 더 극단적으로 만들어야 나타나는가?
5. Selection / Explanation / Strategy를 Rubric에서 분리할 것인가?
