"""Write public reviews.json / interactions.json from *.full.json. Text = LLM text if available (texts_v5.json), else a factual placeholder.
Usage: python make_public_v5.py <root>"""
import json, sys
from pathlib import Path
R = Path(sys.argv[1]) / "data"
RV = json.load(open(R / "reviews.full.json")); IT = json.load(open(R / "interactions.full.json"))
TX = json.load(open(R / "texts_v5.json")) if (R / "texts_v5.json").exists() else {}
BAD = json.load(open(R / "text_problems_v5.json")) if (R / "text_problems_v5.json").exists() else {}
TX = {k: v for k, v in TX.items() if k not in BAD}  # only texts that passed validate_texts_v5.py
NK = {"sheer": "비침", "wrinkle": "구김", "shrink": "세탁 후 줄어듦", "handwash": "손세탁 번거로움", "thin": "얇음", "thick": "두꺼움", "bulky": "퍼져 보임", "stretchy": "신축성 좋음", "casual": "캐주얼함", "formal": "단정함"}
def ph(f):
    part = f["detail_part"]
    return ("[임시] 사이즈 " + f["size_survey"] + (f" · {part} {f['parts'][part]}" if part else "") + (f" · 기장 {f['length_survey']}" if f["length_survey"] != "적당해요" else "")
            + (" · " + ", ".join(NK[n] for n in f["notes"]) if f["notes"] else "") + (f" · {f['advice']} 사세요" if f.get("advice") else ""))
pub = [{k: r[k] for k in ("review_id", "source", "product_id", "user_id", "rating", "size_survey", "length_survey", "created_at", "reviewer")} | {"text": TX.get(r["review_id"]) or ph(r["_facts"]), "injected": False} for r in RV]
txt = {r["review_id"]: r["text"] for r in pub}
inter = []
for it in IT:
    x = {k: v for k, v in it.items() if not k.startswith("_")}
    x["review_text"] = txt.get(it.get("_review_id"))
    if it.get("_feedback_missing"): x["fit_feedback"] = x["fit_part"] = x["length_feedback"] = None
    inter.append(x)
json.dump(pub, open(R / "reviews.json", "w"), ensure_ascii=False, indent=1); json.dump(inter, open(R / "interactions.json", "w"), ensure_ascii=False, indent=1)
print("reviews", len(pub), "with LLM text", sum(1 for r in RV if TX.get(r["review_id"])), "| interactions", len(inter))
