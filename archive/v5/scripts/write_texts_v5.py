"""Write data/texts_v5.json from review facts only. No API calls.

Each review states the size survey, the named part, length (when not 적당),
every note, and advice — and does not invent the other fabric/care traits.
"""
import json, random, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTE = {"sheer": r"비쳐|비침|비치", "wrinkle": r"구김|구겨", "shrink": r"줄었|줄어", "handwash": r"손세탁",
        "thin": r"얇", "thick": r"두꺼|두껍|도톰", "bulky": r"퍼져|부해|부피|퍼보",
        "stretchy": r"신축|스판|늘어나", "casual": r"캐주얼", "formal": r"출근|단정|포멀|격식"}
FORBID = {k: v for k, v in NOTE.items() if k not in ("formal", "stretchy")}
SIZE_OK = {"작아요": r"작|끼|껴|타이트|꽉|조여|조이", "커요": r"커|크|남|넉넉|헐렁|큰", "정사이즈": r"맞|정사이즈|적당|딱"}
OPP = {"작아요": r"넉넉|헐렁|크게 나|커요", "커요": r"끼어|껴요|타이트|작게 나|작아요", "정사이즈": r"작게 나|크게 나|끼어|껴요|헐렁"}
VOICES = ("yo", "banmal", "neyo", "deora", "geodeun", "jyo")
PART_J = {"허리": "가", "가슴": "이", "어깨": "가", "허벅지": "가"}


def problems(r, t):
    f = r["_facts"]; out = []
    if not t or len(t) < 8: return ["empty/too short"]
    if re.search(r"\[임시\]|review_id|size_survey|detail_part", t): out.append("leaked field names")
    if not re.search(SIZE_OK[f["size_survey"]], t): out.append(f"size survey '{f['size_survey']}' not expressed")
    if re.search(OPP[f["size_survey"]], t): out.append(f"contradicts size survey '{f['size_survey']}'")
    if f["size_survey"] == "정사이즈" and f["detail_part"] and not re.search(r"넉넉|여유|통이|커|크|남|내려", t):
        out.append(f"roomy part '{f['detail_part']}' not mentioned")
    if f["size_survey"] != "정사이즈" and f["detail_part"] and f["detail_part"] not in t and not (f["detail_part"] == "가슴" and re.search(r"품|가슴|몸판", t)) \
            and not (f["detail_part"] == "허리" and re.search(r"허리|배", t)):
        out.append(f"part '{f['detail_part']}' not named")
    ls = f["length_survey"]
    if ls == "길어요" and "길" not in t: out.append("length '길어요' missing")
    if ls == "짧아요" and "짧" not in t: out.append("length '짧아요' missing")
    if ls == "적당해요" and re.search(r"기장이? ?(좀 |살짝 |조금 |너무 )?(길|짧)", t): out.append("contradicts length '적당해요'")
    if ls == "길어요" and re.search(r"짧", t): out.append("contradicts length '길어요'")
    if ls == "짧아요" and re.search(r"길(어|다|게)", t): out.append("contradicts length '짧아요'")
    for n in f["notes"]:
        if not re.search(NOTE[n], t): out.append(f"missing mention '{n}'")
    for n, pat in FORBID.items():
        if n not in f["notes"] and re.search(pat, t) and not (n == "thin" and "sheer" in f["notes"]):
            out.append(f"unlisted topic '{n}'")
    adv = f.get("advice")
    if adv and not re.search(r"크게 사|업해|올려|크게 주문|한 치수 크게|한 사이즈 크게" if "크게" in adv else r"작게 사|다운|내려|작게 주문|한 치수 작게|한 사이즈 작게", t):
        out.append("advice missing")
    if not adv and re.search(r"치수 (크게|작게|업|다운)|사이즈 (크게|작게|업|다운) ", t):
        out.append("advice given but not in facts")
    return out


IRREGULAR = {
    "들어요": {"banmal": "들어", "neyo": "드네요", "deora": "들더라고요", "geodeun": "들거든요", "jyo": "들죠"},
    "부드러워요": {"banmal": "부드러워", "neyo": "부드럽네요", "deora": "부드럽더라고요", "geodeun": "부드럽거든요", "jyo": "부드럽죠"},
    "망설여져요": {"banmal": "망설여져", "neyo": "망설여지네요", "deora": "망설여지더라고요", "geodeun": "망설여지거든요", "jyo": "망설여지죠"},
    "어려워요": {"banmal": "어려워", "neyo": "어렵네요", "deora": "어렵더라고요", "geodeun": "어렵거든요", "jyo": "어렵죠"},
    "어울려요": {"banmal": "어울려", "neyo": "어울리네요", "deora": "어울리더라고요", "geodeun": "어울리거든요", "jyo": "어울리죠"},
    "구겨져요": {"banmal": "구겨져", "neyo": "구겨지네요", "deora": "구겨지더라고요", "geodeun": "구겨지거든요", "jyo": "구겨지죠"},
    "올라와요": {"banmal": "올라와", "neyo": "올라오네요", "deora": "올라오더라고요", "geodeun": "올라오거든요", "jyo": "올라오죠"},
    "아니에요": {"banmal": "아니야", "neyo": "아니네요", "deora": "아니더라고요", "geodeun": "아니거든요", "jyo": "아니죠"},
    "보여요": {"banmal": "보여", "neyo": "보이네요", "deora": "보이더라고요", "geodeun": "보이거든요", "jyo": "보이죠"},
    "쉬워요": {"banmal": "쉬워", "neyo": "쉽네요", "deora": "쉽더라고요", "geodeun": "쉽거든요", "jyo": "쉽죠"},
    "비쳐요": {"banmal": "비쳐", "neyo": "비치네요", "deora": "비치더라고요", "geodeun": "비치거든요", "jyo": "비치죠"},
    "조여요": {"banmal": "조여", "neyo": "조이네요", "deora": "조이더라고요", "geodeun": "조이거든요", "jyo": "조이죠"},
    "그래요": {"banmal": "그래", "neyo": "그렇네요", "deora": "그렇더라고요", "geodeun": "그렇거든요", "jyo": "그렇죠"},
    "나아요": {"banmal": "나아", "neyo": "낫네요", "deora": "낫더라고요", "geodeun": "낫거든요", "jyo": "낫죠"},
    "돼요": {"banmal": "돼", "neyo": "되네요", "deora": "되더라고요", "geodeun": "되거든요", "jyo": "되죠"},
    "가요": {"banmal": "가", "neyo": "가네요", "deora": "가더라고요", "geodeun": "가거든요", "jyo": "가죠"},
    "커요": {"banmal": "커", "neyo": "크네요", "deora": "크더라고요", "geodeun": "크거든요", "jyo": "크죠"},
    "예뻐요": {"banmal": "예뻐", "neyo": "예쁘네요", "deora": "예쁘더라고요", "geodeun": "예쁘거든요", "jyo": "예쁘죠"},
    "빨라요": {"banmal": "빨라", "neyo": "빠르네요", "deora": "빠르더라고요", "geodeun": "빠르거든요", "jyo": "빠르죠"},
    "달라요": {"banmal": "달라", "neyo": "다르네요", "deora": "다르더라고요", "geodeun": "다르거든요", "jyo": "다르죠"},
}
GENERIC = [
    ("이에요", {"banmal": "이야", "neyo": "이네요", "deora": "이더라고요", "geodeun": "이거든요", "jyo": "이죠"}),
    ("예요", {"banmal": "야", "neyo": "네요", "deora": "더라고요", "geodeun": "거든요", "jyo": "죠"}),
    ("했어요", {"banmal": "했어", "neyo": "했네요", "deora": "했더라고요", "geodeun": "했거든요", "jyo": "했죠"}),
    ("었어요", {"banmal": "었어", "neyo": "었네요", "deora": "었더라고요", "geodeun": "었거든요", "jyo": "었죠"}),
    ("았어요", {"banmal": "았어", "neyo": "았네요", "deora": "았더라고요", "geodeun": "았거든요", "jyo": "았죠"}),
    ("해요", {"banmal": "해", "neyo": "하네요", "deora": "하더라고요", "geodeun": "하거든요", "jyo": "하죠"}),
    ("어요", {"banmal": "어", "neyo": "네요", "deora": "더라고요", "geodeun": "거든요", "jyo": "죠"}),
    ("아요", {"banmal": "아", "neyo": "네요", "deora": "더라고요", "geodeun": "거든요", "jyo": "죠"}),
]


KEEP_YO = ("것 같아요", "만족해요", "추천해요", "좋겠어요")


def convert_sentence(sent, voice):
    if voice == "yo":
        return sent
    for suf, forms in IRREGULAR.items():
        if sent.endswith(suf):
            return sent[:-len(suf)] + forms[voice]
    for suf, forms in GENERIC:
        if sent.endswith(suf):
            return sent[:-len(suf)] + forms[voice]
    return sent


def voice_ok(sent, voice):
    if voice == "yo":
        return sent.endswith("요")
    if voice == "banmal":
        return not sent.endswith("요")
    if voice == "neyo":
        return sent.endswith("네요")
    if voice == "deora":
        return sent.endswith("더라고요")
    if voice == "geodeun":
        return sent.endswith("거든요")
    if voice == "jyo":
        return sent.endswith("죠")
    return False


def P(mid, end, must):
    return (mid, end, must)


def size_pairs(survey, part, value, rating):
    if survey == "정사이즈" and part == "어깨":
        return [
            P("사이즈는 딱 맞는데 어깨가 크고 ", "사이즈는 딱 맞는데 어깨가 커요", [r"딱|맞|정사이즈", r"어깨", r"커|크|여유|통이|남|넉넉"]),
            P("정사이즈인데 어깨에 여유가 있고 ", "정사이즈인데 어깨에 여유가 있어요", [r"정사이즈", r"어깨", r"여유"]),
            P("전체는 맞는데 어깨가 좀 크고 ", "전체는 맞는데 어깨가 좀 커요", [r"맞", r"어깨", r"커|크"]),
            P("딱 맞는데 어깨 통이 남고 ", "딱 맞는데 어깨 통이 남아요", [r"딱", r"어깨", r"통이|남"]),
            P("정사이즈로 맞는데 어깨가 크고 ", "정사이즈로 맞는데 어깨가 커요", [r"정사이즈|맞", r"어깨", r"커|크"]),
            P("핏은 맞는데 어깨만 넉넉하고 ", "핏은 맞는데 어깨만 넉넉해요", [r"맞", r"어깨", r"넉넉"]),
            P("사이즈 자체는 정사이즈인데 어깨가 넓게 남고 ", "사이즈 자체는 정사이즈인데 어깨가 넓게 남아요", [r"정사이즈", r"어깨", r"남"]),
            P("몸은 딱인데 어깨에 여유가 좀 있고 ", "몸은 딱인데 어깨에 여유가 좀 있어요", [r"딱", r"어깨", r"여유"]),
        ]
    if survey == "정사이즈" and part == "허벅지":
        return [
            P("사이즈는 딱 맞는데 허벅지가 넉넉하고 ", "사이즈는 딱 맞는데 허벅지가 넉넉해요", [r"딱", r"허벅지", r"넉넉"]),
            P("정사이즈인데 허벅지는 여유가 있고 ", "정사이즈인데 허벅지는 여유가 있어요", [r"정사이즈", r"허벅지", r"여유"]),
            P("허리는 맞는데 허벅지 통이 넉넉하고 ", "허리는 맞는데 허벅지 통이 넉넉해요", [r"맞", r"허벅지", r"통이|넉넉"]),
            P("딱 맞는데 허벅지만 여유 있고 ", "딱 맞는데 허벅지만 여유 있어요", [r"딱", r"허벅지", r"여유"]),
            P("정사이즈로 맞는데 허벅지가 좀 넉넉하고 ", "정사이즈로 맞는데 허벅지가 좀 넉넉해요", [r"정사이즈|맞", r"허벅지", r"넉넉"]),
            P("전체 사이즈는 맞고 허벅지에 여유가 있고 ", "전체 사이즈는 맞고 허벅지에 여유가 있어요", [r"맞", r"허벅지", r"여유"]),
            P("정사이즈인데 허벅지 통이 남고 ", "정사이즈인데 허벅지 통이 남아요", [r"정사이즈", r"허벅지", r"통이|남"]),
            P("핏은 딱인데 허벅지만 넉넉한 편이고 ", "핏은 딱인데 허벅지만 넉넉한 편이에요", [r"딱", r"허벅지", r"넉넉"]),
        ]
    if survey == "정사이즈":
        mild = [
            P("정사이즈로 맞고 ", "정사이즈예요", [r"정사이즈"]),
            P("사이즈가 딱 맞고 ", "사이즈가 딱 맞아요", [r"딱|맞"]),
            P("평소 사이즈 그대로 맞고 ", "평소 사이즈 그대로 맞아요", [r"맞"]),
            P("적당하게 잘 맞고 ", "적당하게 잘 맞아요", [r"적당|맞"]),
            P("몸에 딱 맞고 ", "몸에 딱 맞아요", [r"딱|맞"]),
            P("핏이 딱이고 ", "핏이 딱이에요", [r"딱"]),
            P("사이즈는 정사이즈로 나오고 ", "사이즈는 정사이즈로 나왔어요", [r"정사이즈"]),
            P("생각한 대로 맞고 ", "생각한 대로 맞아요", [r"맞"]),
            P("사이즈 실패 없이 맞고 ", "사이즈 실패 없이 맞아요", [r"맞"]),
            P("정사이즈라 편하고 ", "정사이즈라 편해요", [r"정사이즈"]),
            P("줄자 없이도 맞고 ", "줄자 없이도 맞아요", [r"맞"]),
            P("평소 사이즈 그대로 집어 입으니 맞고 ", "평소 사이즈 그대로 집어 입으니 맞아요", [r"맞"]),
        ]
        if rating >= 4:
            mild += [
                P("딱 맞아서 편하고 ", "딱 맞아서 편해요", [r"딱|맞"]),
                P("정사이즈라 바로 입고 나가고 ", "정사이즈라 바로 입고 나갔어요", [r"정사이즈"]),
                P("사이즈 고민이 없을 만큼 맞고 ", "사이즈 고민이 없을 만큼 맞아요", [r"맞"]),
            ]
        elif rating == 3:
            mild += [
                P("사이즈만 보면 정사이즈이고 ", "사이즈만 보면 정사이즈예요", [r"정사이즈"]),
                P("맞긴 맞는데 느낌은 그냥이고 ", "맞긴 맞는데 느낌은 그냥이에요", [r"맞"]),
            ]
        else:
            mild += [
                P("사이즈는 정사이즈인데 별로고 ", "사이즈는 정사이즈인데 별로예요", [r"정사이즈"]),
                P("맞긴 한데 만족스럽진 않고 ", "맞긴 한데 만족스럽진 않아요", [r"맞"]),
            ]
        return mild
    j = PART_J[part]
    if survey == "작아요":
        base = [
            P(f"{part}{j} 작고 ", f"{part}{j} 작아요", [part, r"작"]),
            P(f"{part}{j} 작게 나왔고 ", f"{part}{j} 작게 나왔어요", [part, r"작"]),
            P(f"{part} 쪽이 끼고 ", f"{part} 쪽이 끼어요", [part, r"끼"]),
            P(f"{part}{j} 타이트하고 ", f"{part}{j} 타이트해요", [part, r"타이트"]),
            P(f"{part}{j} 꽉 조이고 ", f"{part}{j} 조이는 편이에요", [part, r"조이"]),
            P(f"생각보다 {part}{j} 작고 ", f"생각보다 {part}{j} 작아요", [part, r"작"]),
            P(f"{part}{j} 끼는 편이고 ", f"{part}{j} 끼는 편이에요", [part, r"끼"]),
            P(f"{part} 라인이 작고 ", f"{part} 라인이 작아요", [part, r"작"]),
        ]
        if part == "허리":
            base += [
                P("밥 먹으면 허리가 끼고 ", "밥 먹으면 허리가 끼어요", [r"허리", r"끼"]),
                P("허리춤이 작고 ", "허리춤이 작아요", [r"허리", r"작"]),
            ]
        if part == "가슴":
            base += [
                P("가슴 품이 작고 ", "가슴 품이 작아요", [r"가슴", r"작"]),
                P("가슴 쪽이 타이트하고 ", "가슴 쪽이 타이트해요", [r"가슴", r"타이트"]),
            ]
        if part == "어깨":
            base += [P("어깨가 좁게 끼고 ", "어깨가 좁게 끼어요", [r"어깨", r"끼"])]
        if part == "허벅지":
            base += [P("허벅지가 끼어서 걷기가 불편하고 ", "허벅지가 끼어서 걷기가 불편해요", [r"허벅지", r"끼"])]
        if rating <= 3:
            base += [P(f"{part}{j} 작아서 불편하고 ", f"{part}{j} 작아서 불편해요", [part, r"작"])]
        else:
            base += [P(f"{part}{j} 작긴 한데 못 입을 정도는 아니고 ", f"{part}{j} 작긴 한데 못 입을 정도는 아니에요", [part, r"작"])]
        return base
    base = [
        P(f"{part}{j} 크고 ", f"{part}{j} 커요", [part, r"커|크"]),
        P(f"{part}{j} 크게 나왔고 ", f"{part}{j} 크게 나왔어요", [part, r"크"]),
        P(f"{part}{j} 넉넉하고 ", f"{part}{j} 넉넉해요", [part, r"넉넉"]),
        P(f"{part}{j} 헐렁하고 ", f"{part}{j} 헐렁해요", [part, r"헐렁"]),
        P(f"{part} 쪽이 남고 ", f"{part} 쪽이 남아요", [part, r"남"]),
        P(f"{part}{j} 큰 편이고 ", f"{part}{j} 큰 편이에요", [part, r"큰"]),
        P(f"생각보다 {part}{j} 크고 ", f"생각보다 {part}{j} 커요", [part, r"커|크"]),
        P(f"{part}{j} 커서 여유가 있고 ", f"{part}{j} 커서 여유가 있어요", [part, r"커|크"]),
    ]
    if part == "허리":
        base += [P("허리에 손이 들어갈 정도로 크고 ", "허리에 손이 들어갈 정도로 커요", [r"허리", r"커|크"])]
    if part == "가슴":
        base += [P("가슴 품이 남고 ", "가슴 품이 남아요", [r"가슴", r"남"])]
    if part == "어깨":
        base += [P("어깨가 떨어져서 헐렁하고 ", "어깨가 떨어져서 헐렁해요", [r"어깨", r"헐렁"])]
    if part == "허벅지":
        base += [P("허벅지 통이 넉넉하고 ", "허벅지 통이 넉넉해요", [r"허벅지", r"넉넉"])]
    if rating <= 2:
        base += [P(f"{part}{j} 너무 커서 못 챙기겠고 ", f"{part}{j} 너무 커서 못 챙기겠어요", [part, r"커|크"])]
    return base


def length_pairs(ls, cat, rating):
    if ls == "적당해요":
        return [
            P("기장도 적당하고 ", "기장도 적당해요", [r"기장", r"적당"]),
            P("기장은 무난하고 ", "기장은 무난해요", [r"기장"]),
            P("기장 수선은 필요 없고 ", "기장 수선은 필요 없어요", [r"기장"]) if cat == "하의" else
            P("기장은 엉덩이 살짝 덮는 정도고 ", "기장은 엉덩이 살짝 덮는 정도예요", [r"기장"]),
            P("기장감은 괜찮은 편이고 ", "기장감은 괜찮은 편이에요", [r"기장"]),
        ]
    hem = "밑단" if cat == "하의" else "총장"
    if ls == "길어요":
        pairs = [
            P("기장이 길고 ", "기장이 길어요", [r"길"]),
            P("기장은 좀 길고 ", "기장은 좀 길어요", [r"길"]),
            P(f"{hem}이 길고 ", f"{hem}이 길어요", [r"길"]),
            P("기장이 길게 나오고 ", "기장이 길게 나왔어요", [r"길"]),
            P("기장이 길어서 한 번 접어 입고 ", "기장이 길어서 한 번 접어 입어요", [r"길"]) if cat == "하의" else
            P("기장이 길어서 엉덩이를 다 덮고 ", "기장이 길어서 엉덩이를 다 덮어요", [r"길"]),
        ]
        if rating <= 3 and cat == "하의":
            pairs.append(P("기장이 길어서 수선했고 ", "기장이 길어서 수선했어요", [r"길"]))
        else:
            pairs.append(P("기장이 길지만 저는 그게 더 좋고 ", "기장이 길지만 저는 그게 더 좋아요", [r"길"]))
        if cat == "하의":
            pairs.append(P("바지 기장이 길고 ", "바지 기장이 길어요", [r"길"]))
        return pairs
    pairs = [
        P("기장이 짧고 ", "기장이 짧아요", [r"짧"]),
        P("기장은 좀 짧고 ", "기장은 좀 짧아요", [r"짧"]),
        P(f"{hem}이 짧고 ", f"{hem}이 짧아요", [r"짧"]),
        P("기장이 짧은 편이고 ", "기장이 짧은 편이에요", [r"짧"]),
        P("기장이 짧아서 발목 위로 올라오고 ", "기장이 짧아서 발목 위로 올라와요", [r"짧"]) if cat == "하의" else
        P("기장이 짧아서 팔 들면 허리가 보이고 ", "기장이 짧아서 팔 들면 허리가 보여요", [r"짧"]),
    ]
    if cat == "하의":
        pairs.append(P("바지 기장이 짧고 ", "바지 기장이 짧아요", [r"짧"]))
    else:
        pairs.append(P("옷 기장이 짧고 ", "옷 기장이 짧아요", [r"짧"]))
    return pairs


NOTES = {
    "thin": [
        P("원단이 얇고 ", "원단이 얇아요", [r"얇"]),
        P("꽤 얇은 편이고 ", "꽤 얇은 편이에요", [r"얇"]),
        P("두께는 얇은 쪽이고 ", "두께는 얇은 쪽이에요", [r"얇"]),
        P("원단이 얇다는 느낌이고 ", "원단이 얇다는 느낌이에요", [r"얇"]),
        P("한 장만 입기엔 얇고 ", "한 장만 입기엔 얇아요", [r"얇"]),
    ],
    "thick": [
        P("도톰하고 ", "도톰해요", [r"도톰"]),
        P("원단이 두꺼운 편이고 ", "원단이 두꺼운 편이에요", [r"두꺼"]),
        P("도톰한 두께감이고 ", "도톰한 두께감이에요", [r"도톰"]),
        P("꽤 두껍게 나오고 ", "꽤 두껍게 나왔어요", [r"두껍"]),
        P("겨울에 걸치기 좋게 도톰하고 ", "겨울에 걸치기 좋게 도톰해요", [r"도톰"]),
    ],
    "sheer": [
        P("얇아서 비치고 ", "얇아서 비쳐요", [r"얇", r"비쳐|비침|비치"]),
        P("비침이 있는 편이고 ", "비침이 있는 편이에요", [r"비침"]),
        P("밝은 데서 비치는 편이고 ", "밝은 데서 비치는 편이에요", [r"비치"]),
        P("속이 좀 비치고 ", "속이 좀 비쳐요", [r"비쳐|비침|비치"]),
        P("얇아서 비침이 있고 ", "얇아서 비침이 있어요", [r"얇", r"비침"]),
    ],
    "wrinkle": [
        P("구김이 잘 가고 ", "구김이 잘 가요", [r"구김"]),
        P("쉽게 구겨지는 편이고 ", "쉽게 구겨지는 편이에요", [r"구겨"]),
        P("구김이 많은 편이고 ", "구김이 많은 편이에요", [r"구김"]),
        P("가방에 넣으면 구겨지고 ", "가방에 넣으면 구겨져요", [r"구겨"]),
        P("구김이 잘 가는 옷이고 ", "구김이 잘 가는 옷이에요", [r"구김"]),
    ],
    "shrink": [
        P("세탁하면 줄어드는 편이고 ", "세탁하면 줄어드는 편이에요", [r"줄어"]),
        P("빨고 나면 줄었고 ", "빨고 나면 줄었어요", [r"줄었"]),
        P("세탁 후에 줄었고 ", "세탁 후에 줄었어요", [r"줄었|줄어"]),
        P("한 번 세탁하니 줄어 있고 ", "한 번 세탁하니 줄어 있어요", [r"줄어"]),
    ],
    "handwash": [
        P("손세탁해야 하는 편이고 ", "손세탁해야 하는 편이에요", [r"손세탁"]),
        P("손세탁이라 번거롭고 ", "손세탁이라 번거로운 편이에요", [r"손세탁"]),
        P("손세탁만 해야 해서 귀찮고 ", "손세탁만 해야 해서 귀찮아요", [r"손세탁"]),
        P("손세탁이 필요한 옷이고 ", "손세탁이 필요한 옷이에요", [r"손세탁"]),
    ],
    "bulky": [
        P("입으면 부해 보이는 편이고 ", "입으면 부해 보이는 편이에요", [r"부해"]),
        P("퍼져 보이는 편이고 ", "퍼져 보이는 편이에요", [r"퍼져"]),
        P("부피가 있는 편이고 ", "부피가 있는 편이에요", [r"부피"]),
        P("걸치면 좀 퍼져 보이고 ", "걸치면 좀 퍼져 보여요", [r"퍼져"]),
        P("거울 보니 부해 보이고 ", "거울 보니 부해 보여요", [r"부해"]),
    ],
    "stretchy": [
        P("신축성이 좋고 ", "신축성이 좋아요", [r"신축"]),
        P("스판이 들어 있고 ", "스판이 들어 있어요", [r"스판"]),
        P("잘 늘어나는 편이고 ", "잘 늘어나는 편이에요", [r"늘어나"]),
        P("신축 덕분에 움직이기 좋고 ", "신축 덕분에 움직이기 좋아요", [r"신축"]),
        P("스판감이 있어서 편하고 ", "스판감이 있어서 편해요", [r"스판"]),
    ],
    "casual": [
        P("캐주얼한 편이고 ", "캐주얼한 편이에요", [r"캐주얼"]),
        P("격식 있는 자리엔 캐주얼하고 ", "격식 있는 자리엔 캐주얼해요", [r"캐주얼"]),
        P("편한 대신 캐주얼하고 ", "편한 대신 캐주얼해요", [r"캐주얼"]),
        P("캐주얼해서 편한 자리에 어울리고 ", "캐주얼해서 편한 자리에 어울려요", [r"캐주얼"]),
    ],
    "formal": [
        P("단정한 편이고 ", "단정한 편이에요", [r"단정"]),
        P("출근룩으로 좋고 ", "출근룩으로 좋아요", [r"출근"]),
        P("포멀한 느낌이고 ", "포멀한 느낌이에요", [r"포멀"]),
        P("격식 있는 자리에도 괜찮고 ", "격식 있는 자리에도 괜찮아요", [r"격식"]),
        P("단정해서 출근할 때 좋고 ", "단정해서 출근할 때 좋아요", [r"단정", r"출근"]),
    ],
}

EXTRA = {
    "배송": {
        "pos": [P("배송도 빠르고 ", "배송도 빨라요", [r"배송"]), P("배송이 금방 왔고 ", "배송이 금방 왔어요", [r"배송"]), P("배송은 다음 날에 왔고 ", "배송은 다음 날에 왔어요", [r"배송"])],
        "mid": [P("배송은 보통이고 ", "배송은 보통이에요", [r"배송"]), P("배송 속도는 무난하고 ", "배송 속도는 무난해요", [r"배송"])],
        "neg": [P("배송은 좀 걸렸고 ", "배송은 좀 걸렸어요", [r"배송"]), P("배송이 느린 편이고 ", "배송이 느린 편이에요", [r"배송"])],
    },
    "색감": {
        "pos": [P("색감이 예쁘고 ", "색감이 예뻐요", [r"색"]), P("색이 화면이랑 비슷하고 ", "색이 화면이랑 비슷해요", [r"색"]), P("색깔이 마음에 들고 ", "색깔이 마음에 들어요", [r"색"])],
        "mid": [P("색감은 무난하고 ", "색감은 무난해요", [r"색"]), P("색은 화면이랑 많이 다르지 않고 ", "색은 화면이랑 많이 다르지 않아요", [r"색"])],
        "neg": [P("색이 사진이랑 다르고 ", "색이 사진이랑 달라요", [r"색"]), P("색감이 탁한 편이고 ", "색감이 탁한 편이에요", [r"색"])],
    },
    "가격": {
        "pos": [P("가격 대비 만족이고 ", "가격 대비 만족이에요", [r"가격"]), P("가격도 괜찮은 편이고 ", "가격도 괜찮은 편이에요", [r"가격"]), P("이 가격이면 잘 산 것 같고 ", "이 가격이면 잘 산 것 같아요", [r"가격"])],
        "mid": [P("가격은 그냥 그렇고 ", "가격은 그냥 그래요", [r"가격"]), P("가격은 보통인 편이고 ", "가격은 보통인 편이에요", [r"가격"])],
        "neg": [P("가격이 아쉬운 편이고 ", "가격이 아쉬운 편이에요", [r"가격"]), P("가격 생각하면 망설여지고 ", "가격 생각하면 망설여져요", [r"가격"])],
    },
    "포장": {
        "pos": [P("포장도 깔끔하고 ", "포장도 깔끔했어요", [r"포장"]), P("포장이 정돈돼 있고 ", "포장이 정돈돼 있어요", [r"포장"])],
        "mid": [P("포장은 보통이고 ", "포장은 보통이에요", [r"포장"]), P("포장 상태는 무난하고 ", "포장 상태는 무난해요", [r"포장"])],
        "neg": [P("포장이 허술한 편이고 ", "포장이 허술한 편이에요", [r"포장"]), P("포장이 좀 찌그러져 있고 ", "포장이 좀 찌그러져 있어요", [r"포장"])],
    },
    "원단 촉감": {
        "pos": [P("촉감이 부드럽고 ", "촉감이 부드러워요", [r"촉감"]), P("만졌을 때 촉감이 좋고 ", "만졌을 때 촉감이 좋아요", [r"촉감"]), P("촉감이 편한 편이고 ", "촉감이 편한 편이에요", [r"촉감"])],
        "mid": [P("촉감은 무난하고 ", "촉감은 무난해요", [r"촉감"]), P("촉감은 평범한 편이고 ", "촉감은 평범한 편이에요", [r"촉감"])],
        "neg": [P("촉감이 까슬하고 ", "촉감이 까슬해요", [r"촉감"]), P("촉감이 거친 편이고 ", "촉감이 거친 편이에요", [r"촉감"])],
    },
    "코디": {
        "pos": [P("코디하기 쉽고 ", "코디하기 쉬워요", [r"코디"]), P("데일리 코디에 잘 어울리고 ", "데일리 코디에 잘 어울려요", [r"코디"]), P("혼자 코디해도 무난하고 ", "혼자 코디해도 무난해요", [r"코디"])],
        "mid": [P("코디는 무난한 편이고 ", "코디는 무난한 편이에요", [r"코디"]), P("코디 폭은 보통이고 ", "코디 폭은 보통이에요", [r"코디"])],
        "neg": [P("코디가 잘 안 살고 ", "코디가 잘 안 살아요", [r"코디"]), P("코디하기 애매한 편이고 ", "코디하기 애매한 편이에요", [r"코디"])],
    },
}

TONE = {
    5: [
        P("마음에 들고 ", "마음에 들어요", []),
        P("정말 만족스럽고 ", "정말 만족해요", []),
        P("너무 좋고 ", "너무 좋아요", []),
        P("잘 산 것 같고 ", "잘 산 것 같아요", []),
        P("재구매할 것 같고 ", "재구매할 것 같아요", []),
        P("강추인 편이고 ", "강추예요", []),
        P("기대 이상이고 ", "기대 이상이에요", []),
        P("자주 입게 되고 ", "자주 입게 돼요", []),
    ],
    4: [
        P("전반적으로 괜찮고 ", "전반적으로 괜찮아요", []),
        P("대체로 만족이고 ", "대체로 만족이에요", []),
        P("무난하게 좋고 ", "무난하게 좋아요", []),
        P("한 가지만 빼면 만족이고 ", "한 가지만 빼면 만족이에요", []),
        P("입을 만하고 ", "입을 만해요", []),
        P("나쁘진 않고 ", "나쁘진 않아요", []),
    ],
    3: [
        P("그냥 그런 편이고 ", "그냥 그런 편이에요", []),
        P("호불호가 갈릴 것 같고 ", "호불호가 갈릴 것 같아요", []),
        P("특별한 느낌은 없고 ", "특별한 느낌은 없어요", []),
        P("기대만큼은 아니고 ", "기대만큼은 아니에요", []),
        P("무난한 수준이고 ", "무난한 수준이에요", []),
        P("한두 번 입을 것 같고 ", "한두 번 입을 것 같아요", []),
    ],
    2: [
        P("별로인 편이고 ", "별로인 편이에요", []),
        P("실망인 편이고 ", "실망이에요", []),
        P("아쉬운 구매이고 ", "아쉬운 구매예요", []),
        P("다시 사진 않을 것 같고 ", "다시 사진 않을 것 같아요", []),
        P("기대보다 못하고 ", "기대보다 못해요", []),
        P("추천하긴 어렵고 ", "추천하긴 어려워요", []),
    ],
}

FILLERS = {
    5: [
        P("벌써 여러 번 입었고 ", "벌써 여러 번 입었어요", []),
        P("옷장에서 제일 먼저 꺼내 입고 ", "옷장에서 제일 먼저 꺼내 입어요", []),
        P("주변에 물어보는 사람이 있고 ", "주변에 물어보는 사람이 있어요", []),
        P("이번 달에 잘 고른 옷이고 ", "이번 달에 잘 고른 옷이에요", []),
        P("입고 나가면 기분이 좋고 ", "입고 나가면 기분이 좋아요", []),
        P("실물이 더 나은 편이고 ", "실물이 더 나은 편이에요", []),
        P("계속 입게 될 것 같고 ", "계속 입게 될 것 같아요", []),
        P("받아 보고 바로 입었고 ", "받아 보고 바로 입었어요", []),
        P("주말마다 손이 가고 ", "주말마다 손이 가요", []),
        P("후회는 없는 편이고 ", "후회는 없는 편이에요", []),
        P("사진보다 실물이 낫고 ", "사진보다 실물이 나아요", []),
        P("한동안 이것만 입을 것 같고 ", "한동안 이것만 입을 것 같아요", []),
        P("친구도 따라 샀고 ", "친구도 따라 샀어요", []),
        P("평일에도 자주 입고 ", "평일에도 자주 입어요", []),
        P("색 다른 걸로 하나 더 살까 고민 중이고 ", "색 다른 걸로 하나 더 살까 고민 중이에요", []),
        P("가족들도 괜찮다고 했고 ", "가족들도 괜찮다고 했어요", []),
        P("기본템으로 딱이고 ", "기본템으로 딱이에요", []),
        P("세일할 때 사서 더 좋았고 ", "세일할 때 사서 더 좋았어요", []),
        P("이 브랜드 처음인데 괜찮고 ", "이 브랜드 처음인데 괜찮아요", []),
        P("상세컷이랑 거의 같고 ", "상세컷이랑 거의 같아요", []),
    ],
    4: [
        P("며칠 입어 본 느낌이고 ", "며칠 입어 본 느낌이에요", []),
        P("전체적으로는 입을 만하고 ", "전체적으로는 입을 만해요", []),
        P("나쁜 구매는 아니고 ", "나쁜 구매는 아니에요", []),
        P("실물로 보니 무난하고 ", "실물로 보니 무난해요", []),
        P("자주 입게 될 것 같고 ", "자주 입게 될 것 같아요", []),
        P("기대와 비슷한 편이고 ", "기대와 비슷한 편이에요", []),
        P("한 번 더 입을 의사는 있고 ", "한 번 더 입을 의사는 있어요", []),
        P("받아 본 날 바로 걸쳤고 ", "받아 본 날 바로 걸쳤어요", []),
        P("가격 생각하면 이 정도면 되고 ", "가격 생각하면 이 정도면 돼요", []),
        P("특별하진 않아도 손은 가고 ", "특별하진 않아도 손은 가요", []),
        P("후기 보고 샀는데 대체로 비슷하고 ", "후기 보고 샀는데 대체로 비슷해요", []),
        P("데일리로 돌려 입기 괜찮고 ", "데일리로 돌려 입기 괜찮아요", []),
        P("두어 번 입어 봤고 ", "두어 번 입어 봤어요", []),
        P("평범하게 입기 좋고 ", "평범하게 입기 좋아요", []),
    ],
    3: [
        P("사람마다 다를 것 같고 ", "사람마다 다를 것 같아요", []),
        P("썩 특별하진 않고 ", "썩 특별하진 않아요", []),
        P("입긴 하는데 애매하고 ", "입긴 하는데 애매해요", []),
        P("한두 번 입고 말 것 같고 ", "한두 번 입고 말 것 같아요", []),
        P("완전 실패는 아닌 편이고 ", "완전 실패는 아닌 편이에요", []),
        P("그냥 보관만 하게 될 것 같고 ", "그냥 보관만 하게 될 것 같아요", []),
    ],
    2: [
        P("제 기준엔 아쉬운 편이고 ", "제 기준엔 아쉬운 편이에요", []),
        P("입고 나서 후회했고 ", "입고 나서 후회했어요", []),
        P("다시 고르진 않을 것 같고 ", "다시 고르진 않을 것 같아요", []),
        P("기대했던 옷은 아니고 ", "기대했던 옷은 아니에요", []),
        P("옷장에 넣어 두고 안 보게 되고 ", "옷장에 넣어 두고 안 보게 돼요", []),
        P("돈이 아까운 기분이고 ", "돈이 아까운 기분이에요", []),
    ],
}

ADVICE = {
    "크게": [
        P("한 치수 크게 사는 걸 추천하고 ", "한 치수 크게 사는 걸 추천해요", [r"한 치수 크게|크게 사"]),
        P("한 사이즈 크게 주문하는 게 좋고 ", "한 사이즈 크게 주문하는 게 좋아요", [r"한 사이즈 크게|크게 주문"]),
        P("한 치수 크게 사면 좋겠고 ", "한 치수 크게 사면 좋겠어요", [r"한 치수 크게|크게 사"]),
        P("한 치수 업해서 사는 편이 좋고 ", "한 치수 업해서 사는 편이 좋아요", [r"업해"]),
        P("다음엔 한 치수 크게 살 것 같고 ", "다음엔 한 치수 크게 살 것 같아요", [r"한 치수 크게"]),
        P("크게 사서 입는 걸 추천하고 ", "크게 사서 입는 걸 추천해요", [r"크게 사"]),
    ],
    "작게": [
        P("한 치수 작게 사는 걸 추천하고 ", "한 치수 작게 사는 걸 추천해요", [r"한 치수 작게|작게 사"]),
        P("한 사이즈 작게 주문하는 게 좋고 ", "한 사이즈 작게 주문하는 게 좋아요", [r"한 사이즈 작게|작게 주문"]),
        P("사이즈는 다운해서 보는 게 좋고 ", "사이즈는 다운해서 보는 게 좋아요", [r"다운"]),
        P("한 치수 작게 사면 좋겠고 ", "한 치수 작게 사면 좋겠어요", [r"한 치수 작게|작게 사"]),
        P("다음엔 한 치수 작게 살 것 같고 ", "다음엔 한 치수 작게 살 것 같아요", [r"한 치수 작게"]),
        P("작게 사서 입는 걸 추천하고 ", "작게 사서 입는 걸 추천해요", [r"작게 사"]),
    ],
}

OPEN_ANY = ["", "", "", "", "", "", "", "", "솔직히 ", "일단 ", "음 일단 ", "후기 남겨요 ", "고민하다 샀는데 ", "세일 때 샀는데 ", "출근용으로 샀는데 ", "입어 보니 ", "받아 보니 ", "제 기준엔 ", "실착해 보니 ",
           "막상 입어 보니 ", "착용해 보니 ", "거울로 보니 ", "며칠 입어 보니 ", "결론만 말하면 "]
OPEN_POS = ["와 ", "오 ", "은근 ", "생각보다 "]
OPEN_NEG = ["음 ", "하 ", "솔직히 아쉽게도 "]

CLEAN_RE = re.compile(
    r"작|커요|크게|끼어|타이트|헐렁|넉넉|길|짧|얇|두꺼|두껍|도톰|비치|비쳐|비침|구김|구겨|줄어|줄었|손세탁|"
    r"캐주얼|퍼져|부해|부피|신축|스판|늘어|출근|단정|포멀|격식|치수|헐|조여|꽉|여유|통이"
)


def tone_key(rating):
    return rating if rating in TONE else 3


def extra_key(rating):
    if rating >= 4:
        return "pos"
    if rating == 3:
        return "mid"
    return "neg"


def pick(rng, seq):
    return seq[rng.randrange(len(seq))]


def render_group(bits):
    return "".join(b[0] for b in bits[:-1]) + bits[-1][1]


def self_test():
    bad = []
    pools = []
    for survey in ("작아요", "커요"):
        for part in PART_J:
            pools.append((size_pairs(survey, part, None, 5), OPP[survey]))
    pools.append((size_pairs("정사이즈", None, None, 5), OPP["정사이즈"]))
    pools.append((size_pairs("정사이즈", "어깨", "커요", 5), OPP["정사이즈"]))
    pools.append((size_pairs("정사이즈", "허벅지", "넉넉해요", 5), OPP["정사이즈"]))
    for ls in ("길어요", "짧아요", "적당해요"):
        for cat in ("상의", "하의"):
            pools.append((length_pairs(ls, cat, 4), None))
    for pairs in NOTES.values():
        pools.append((pairs, None))
    for topic in EXTRA.values():
        for pairs in topic.values():
            pools.append((pairs, None))
    for pairs in list(TONE.values()) + list(FILLERS.values()) + list(ADVICE.values()):
        pools.append((pairs, None))
    for pairs, opp in pools:
        for mid, end, musts in pairs:
            if opp and re.search(opp, mid + end):
                bad.append(("opp", mid, end, opp))
            for voice in VOICES:
                got = convert_sentence(end, voice)
                if not voice_ok(got, voice) and not end.endswith(KEEP_YO):
                    bad.append(("voice", voice, end, got))
                for m in musts:
                    if not re.search(m, mid) or not re.search(m, got):
                        bad.append(("must", m, voice, mid, got))
    for bucket in list(TONE.values()) + list(FILLERS.values()):
        for mid, end, _ in bucket:
            if CLEAN_RE.search(mid) or CLEAN_RE.search(end):
                bad.append(("clean", mid, end, CLEAN_RE.search(mid or end).group(0) if CLEAN_RE.search(mid + end) else ""))
            for voice in VOICES:
                got = convert_sentence(end, voice)
                if not voice_ok(got, voice) and not end.endswith(KEEP_YO):
                    bad.append(("fill-voice", voice, end, got))
    # length character safety
    for cat in ("상의", "하의"):
        for mid, end, _ in length_pairs("적당해요", cat, 4):
            if re.search(r"길|짧", mid + end):
                bad.append(("len-ok", mid, end))
        for mid, end, _ in length_pairs("길어요", cat, 4):
            if "짧" in mid + end or "길" not in mid or "길" not in end:
                bad.append(("len-long", mid, end))
        for mid, end, _ in length_pairs("짧아요", cat, 4):
            if re.search(r"길", mid + end) or "짧" not in mid or "짧" not in end:
                bad.append(("len-short", mid, end))
    if bad:
        for row in bad[:25]:
            print("SELFTEST", row)
        raise SystemExit(f"self-test failed: {len(bad)}")


def build(fact, review, salt):
    rng = random.Random(fact["review_id"] + ":" + str(salt))
    f = review["_facts"]
    rating = f["rating"]
    if rating <= 2:
        voice = pick(rng, ("yo", "yo", "banmal"))
    else:
        voice = pick(rng, ("yo", "yo", "yo", "yo", "yo", "banmal", "banmal", "neyo", "deora", "jyo"))
    style = fact["style"]["length"]
    cat = fact["category"]
    notes = list(f["notes"])
    if "sheer" in notes and "thin" in notes:
        notes = [n for n in notes if n != "thin"]
    rng.shuffle(notes)

    size = pick(rng, size_pairs(f["size_survey"], f["detail_part"], f["parts"].get(f["detail_part"]) if f["detail_part"] else None, rating))
    length = None
    if f["length_survey"] != "적당해요" or (style != "short" and rng.random() < (0.75 if style == "long" else 0.45)):
        if f["length_survey"] != "적당해요" or style != "short":
            if f["length_survey"] != "적당해요" or rng.random() < (0.8 if style == "long" else 0.5):
                length = pick(rng, length_pairs(f["length_survey"], cat, rating))
    if f["length_survey"] != "적당해요":
        length = pick(rng, length_pairs(f["length_survey"], cat, rating))
    note_bits = [pick(rng, NOTES[n]) for n in notes]
    extra = None
    topic = fact["style"]["extra_topic"]
    if topic:
        extra = pick(rng, EXTRA[topic][extra_key(rating)])
    advice = None
    if f.get("advice"):
        advice = pick(rng, ADVICE["크게" if "크게" in f["advice"] else "작게"])
    tone = pick(rng, TONE[tone_key(rating)])
    for _ in range(10):
        if not (advice and "추천" in tone[1] and "추천" in advice[1]):
            break
        tone = pick(rng, TONE[tone_key(rating)])
    filler_pool = FILLERS[tone_key(rating)][:]
    rng.shuffle(filler_pool)

    def take_filler():
        return filler_pool.pop() if filler_pool else pick(rng, FILLERS[tone_key(rating)])

    if style == "short":
        bits = [size]
        if length:
            bits.append(length)
        bits.extend(note_bits)
        if extra:
            bits.append(extra)
        if advice:
            bits.append(advice)
        # tone only when the sentence would otherwise be a bare fact
        if len(bits) <= 2 or rating <= 3:
            bits.append(tone)
        groups = [bits]
    elif style == "medium":
        g1 = [size] + ([length] if length else [])
        g2 = note_bits + ([extra] if extra else []) + ([advice] if advice else []) + [tone]
        if len(g2) == 1 and not note_bits and not extra and not advice and rng.random() < 0.5:
            g2 = [tone, take_filler()]
        groups = [g1, g2] if len(g2) <= 3 else [g1, g2[:2], g2[2:]]
    else:
        g1 = [size] + ([length] if length else [])
        groups = [g1]
        rest = note_bits[:]
        while rest:
            groups.append(rest[:2])
            rest = rest[2:]
        if len(groups[0]) + 0 and len(groups) == 1 and False:
            pass
        tail = ([extra] if extra else []) + ([advice] if advice else []) + [tone]
        groups.append(tail)
        target = 3 if rng.random() < 0.6 else 4
        while len(groups) < target:
            groups.insert(-1, [take_filler()])
        while len(groups) > 4:
            groups = groups[:-2] + [groups[-2] + groups[-1]]

    shown = fact["reviewer_shown"]
    prefix = ""
    if shown.get("height_cm") and style == "long" and rng.random() < 0.34:
        groups = [[P("", f"키 {shown['height_cm']}cm에 몸무게 {shown['weight_kg']}kg이고 {shown['selected_size']} 입었어요", [])]] + groups
        while len(groups) > 4:
            groups = groups[:-2] + [groups[-2] + groups[-1]]
    elif rng.random() < (0.12 if style == "short" else 0.22):
        sz = shown["selected_size"]
        prefix = pick(rng, (f"{sz} 골랐는데 ", f"{sz} 입었는데 ", f"{sz}로 주문했는데 ", f"{sz} 기준으론 ", f"평소 {sz}인데 "))
    else:
        if rating >= 4 and rng.random() < 0.35:
            prefix = pick(rng, OPEN_POS + OPEN_ANY)
        elif rating <= 2:
            prefix = pick(rng, OPEN_NEG + OPEN_ANY)
        else:
            prefix = pick(rng, OPEN_ANY)

    suffix = ""
    roll = rng.random()
    if rating >= 5 and roll < 0.42:
        suffix = "ㅎㅎ" if roll < 0.28 else "ㅋㅋ"
    elif rating == 4 and roll < 0.22:
        suffix = "ㅎㅎ"
    elif rating <= 2 and roll < 0.55:
        suffix = "ㅠㅠ"
    punct = ""
    if suffix:
        punct = ""
    elif rating >= 5 and rng.random() < 0.12:
        punct = "!"
    elif voice == "yo" and rating >= 4 and rng.random() < 0.1:
        punct = "~"
    elif rng.random() < 0.1 and voice in ("banmal", "jyo"):
        punct = ""
    else:
        punct = "."

    yo_sents = [render_group(g) for g in groups]
    if prefix:
        yo_sents[0] = prefix + yo_sents[0]
    if voice not in ("yo", "banmal") and yo_sents[-1].endswith(KEEP_YO):
        voice = "yo"  # '것 같죠', '만족하죠' 같은 어색한 변환 방지
    if voice in ("yo", "banmal"):
        sents = [convert_sentence(s, voice) for s in yo_sents]
    else:
        sents = yo_sents[:]
        sents[-1] = convert_sentence(yo_sents[-1], voice)
    if suffix:
        sents[-1] = sents[-1] + suffix
    if len(sents) == 1:
        text = sents[0] + punct
    else:
        text = ". ".join(sents[:-1]) + ". " + sents[-1] + punct
    text = re.sub(r" +", " ", text).strip()
    return text, voice


def semantic(fact, review, text):
    f = review["_facts"]
    out = []
    shown = fact["reviewer_shown"]
    if shown.get("height_cm") is None and re.search(r"체형|몸무게|키 \d|cm|kg", text):
        out.append("body mention without height")
    ls = f["length_survey"]
    if ls == "적당해요" and re.search(r"길|짧", text):
        out.append("length leak")
    if ls == "길어요" and "짧" in text:
        out.append("short leak")
    if ls == "짧아요" and re.search(r"길", text):
        out.append("long leak")
    if f["size_survey"] == "작아요" and re.search(r"넉넉|헐렁|커요|크게 나|큰 편", text):
        out.append("big leak")
    if f["size_survey"] == "커요" and re.search(r"작아요|끼어|껴요|타이트|작게 나|조여|꽉 끼", text):
        out.append("small leak")
    if f["size_survey"] == "정사이즈" and not f["detail_part"] and re.search(r"커요|넉넉|헐렁|작아요|타이트", text):
        out.append("true-size leak")
    topic = fact["style"]["extra_topic"]
    if topic == "배송" and "배송" not in text:
        out.append("extra")
    if topic == "색감" and "색" not in text:
        out.append("extra")
    if topic == "가격" and "가격" not in text:
        out.append("extra")
    if topic == "포장" and "포장" not in text:
        out.append("extra")
    if topic == "원단 촉감" and "촉감" not in text:
        out.append("extra")
    if topic == "코디" and "코디" not in text:
        out.append("extra")
    if f["detail_part"] and f["detail_part"] not in text:
        out.append("part")
    nsent = text.count(".") + text.count("!") + (0 if text.endswith((".", "!", "~", "ㅎㅎ", "ㅋㅋ", "ㅠㅠ")) else 1)
    # rough sentence count: periods plus final
    periods = len(re.findall(r"[.!~]", text))
    if text.endswith(("ㅎㅎ", "ㅋㅋ", "ㅠㅠ", "요", "다", "어", "아", "야", "죠", "요", "네")) and not text.endswith((".", "!", "~")):
        periods += 1
    style = fact["style"]["length"]
    if style == "short" and text.count(". ") + text.count("! ") >= 1:
        out.append("short not one sentence")
    return out


def main():
    self_test()
    facts = [json.loads(line) for line in open(ROOT / "data/review_facts_v5.jsonl", encoding="utf-8")]
    reviews = {r["review_id"]: r for r in json.load(open(ROOT / "data/reviews.full.json", encoding="utf-8"))}
    texts, failed = {}, []
    used = set()
    for fact in facts:
        review = reviews[fact["review_id"]]
        chosen = None
        last = None
        for salt in range(60):
            text, voice = build(fact, review, salt)
            prob = problems(review, text)
            sem = semantic(fact, review, text)
            last = (prob, sem, text, voice)
            if prob or sem or text in used:
                continue
            if any(not voice_ok(s, voice) for s in re.split(r"[.!] ", text.rstrip(".!~ㅎㅎㅋㅋㅠㅠ")) if s and voice == "yo" and False):
                continue
            chosen = text
            break
        if not chosen:
            failed.append((fact["review_id"], last))
            continue
        used.add(chosen)
        texts[fact["review_id"]] = chosen
    out = ROOT / "data/texts_v5.json"
    json.dump(texts, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"wrote {len(texts)} failed {len(failed)}")
    for row in failed[:12]:
        print(row[0], row[1][0], row[1][1], row[1][3], row[1][2][:140])
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
