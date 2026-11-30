"""Export one line per review with exactly the facts its text must express (no hidden data beyond what the review itself reveals).
Priority 1 = reviews of candidate products used by the v5 inputs (agent and judges will actually read these).
Usage: python scripts/export_facts_v5.py   (run from the v5 folder)"""
import json, random
from pathlib import Path
R = Path(".")
RV = json.load(open(R / "data/reviews.full.json"))
cases = json.load(open(R / "results/multi_condition_cases_v5.json"))
prio = {pid for c in cases for pid in c["candidates"]}
NOTE = {"sheer": "얇아서 비침", "wrinkle": "구김이 잘 감", "shrink": "세탁 후 줄어듦", "handwash": "손세탁해야 해서 번거로움", "thin": "원단이 얇음",
        "thick": "원단이 두껍거나 도톰함", "bulky": "입으면 부해 보이거나 퍼져 보임", "stretchy": "신축성이 좋음", "casual": "격식 있는 자리엔 캐주얼함", "formal": "단정한 느낌, 출근룩으로 좋음"}
rng = random.Random(9)
rows = []
for r in RV:
    f = r["_facts"]; part = f["detail_part"]
    rows.append({"review_id": r["review_id"], "priority": 1 if r["product_id"] in prio else 2,
                 "product_name": f["product_name"], "category": "하의" if f["category"] == "bottom" else "상의",
                 "rating": f["rating"], "size_survey": f["size_survey"],
                 "detail_part": part, "detail_value": f["parts"].get(part) if part else None,
                 "length_survey": f["length_survey"], "mention": [NOTE[n] for n in f["notes"]],
                 "advice": (f["advice"] + " 사라고 권하기") if f.get("advice") else None,
                 "style": {"length": rng.choice(["short", "short", "medium", "medium", "long"]),
                           "extra_topic": rng.choice([None, None, None, "배송", "색감", "가격", "포장", "원단 촉감", "코디"])},
                 "reviewer_shown": r["reviewer"]})
rows.sort(key=lambda x: (x["priority"], x["review_id"]))
for i, x in enumerate(rows): x["batch"] = i // 100 + 1
with open(R / "data/review_facts_v5.jsonl", "w") as f:
    for x in rows: f.write(json.dumps(x, ensure_ascii=False) + "\n")
print("reviews", len(rows), "| priority 1:", sum(x["priority"] == 1 for x in rows), "| batches", rows[-1]["batch"])
