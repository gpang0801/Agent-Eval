"""Check written review texts against their facts. Reads data/texts_v5.json ({review_id: text}).
Prints counts and writes data/text_problems_v5.json ({review_id: [problems]}). Exit code 1 if any problem.
Usage: python scripts/validate_texts_v5.py"""
import json, re, sys
from pathlib import Path
R = Path(".")
RV = {r["review_id"]: r for r in json.load(open(R / "data/reviews.full.json"))}
TX = json.load(open(R / "data/texts_v5.json")) if (R / "data/texts_v5.json").exists() else {}
NOTE = {"sheer": r"비쳐|비침|비치", "wrinkle": r"구김|구겨", "shrink": r"줄었|줄어", "handwash": r"손세탁", "thin": r"얇", "thick": r"두꺼|두껍|도톰",
        "bulky": r"퍼져|부해|부피|퍼보", "stretchy": r"신축|스판|늘어나", "casual": r"캐주얼", "formal": r"출근|단정|포멀|격식"}
FORBID = {k: v for k, v in NOTE.items() if k not in ("formal", "stretchy")}
SIZE_OK = {"작아요": r"작|끼|껴|타이트|꽉|조여|조이", "커요": r"커|크|남|넉넉|헐렁|큰", "정사이즈": r"맞|정사이즈|적당|딱"}
OPP = {"작아요": r"넉넉|헐렁|크게 나|커요", "커요": r"끼어|껴요|타이트|작게 나|작아요", "정사이즈": r"작게 나|크게 나|끼어|껴요|헐렁"}
def problems(r, t):
    f = r["_facts"]; out = []
    if not t or len(t) < 8: return ["empty/too short"]
    if re.search(r"\[임시\]|review_id|size_survey|detail_part", t): out.append("leaked field names")
    if not re.search(SIZE_OK[f["size_survey"]], t): out.append(f"size survey '{f['size_survey']}' not expressed")
    if re.search(OPP[f["size_survey"]], t): out.append(f"contradicts size survey '{f['size_survey']}'")
    if f["size_survey"] == "정사이즈" and f["detail_part"] and not re.search(r"넉넉|여유|통이|커|크|남|내려", t): out.append(f"roomy part '{f['detail_part']}' not mentioned")
    if f["size_survey"] != "정사이즈" and f["detail_part"] and f["detail_part"] not in t and not (f["detail_part"] == "가슴" and re.search(r"품|가슴|몸판", t)) \
            and not (f["detail_part"] == "허리" and re.search(r"허리|배", t)): out.append(f"part '{f['detail_part']}' not named")
    ls = f["length_survey"]
    if ls == "길어요" and "길" not in t: out.append("length '길어요' missing")
    if ls == "짧아요" and "짧" not in t: out.append("length '짧아요' missing")
    if ls == "적당해요" and re.search(r"기장이? ?(좀 |살짝 |조금 |너무 )?(길|짧)", t): out.append("contradicts length '적당해요'")
    if ls == "길어요" and re.search(r"짧", t): out.append("contradicts length '길어요'")
    if ls == "짧아요" and re.search(r"길(어|다|게)", t): out.append("contradicts length '짧아요'")
    for n in f["notes"]:
        if not re.search(NOTE[n], t): out.append(f"missing mention '{n}'")
    for n, pat in FORBID.items():
        if n not in f["notes"] and re.search(pat, t) and not (n == "thin" and "sheer" in f["notes"]): out.append(f"unlisted topic '{n}'")
    adv = f.get("advice")
    if adv and not re.search(r"크게 사|업해|올려|크게 주문|한 치수 크게|한 사이즈 크게" if "크게" in adv else r"작게 사|다운|내려|작게 주문|한 치수 작게|한 사이즈 작게", t): out.append("advice missing")
    if not adv and re.search(r"치수 (크게|작게|업|다운)|사이즈 (크게|작게|업|다운) ", t): out.append("advice given but not in facts")
    return out
bad = {rid: p for rid, r in RV.items() if rid in TX and (p := problems(r, TX[rid]))}
json.dump(bad, open(R / "data/text_problems_v5.json", "w"), ensure_ascii=False, indent=1)
print(f"written {len(TX)}/{len(RV)} | ok {len(TX) - len(bad)} | problems {len(bad)}")
for rid, p in list(bad.items())[:15]: print(" ", rid, p, "|", TX[rid][:60])
sys.exit(1 if bad else 0)
