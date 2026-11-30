"""Find (user, on-sale product) pairs where the VISIBLE evidence sources point to different sizes (inter-context conflict).
Sources (all visible to the agent):
  label   : the size label the user most often wore with '정사이즈' feedback in this category (letter sizes)
  measure : monotone inference from history garment measures + feedback (same fit for tops, banding excluded)
  similar : reviews of THIS product by similar-body reviewers (|dh|<=4cm, |dw|<=5kg, body shown) -> sizes reported 정사이즈 / not
  advice  : a review on this product advises '한 치수 크게/작게'
  part    : main part fits at size X but history shows the secondary part (thigh/shoulder) was tight at <= this measure
Hidden truth = sizes that fully fit (length ignored). Usage: python conflicts_v5.py <root>"""
import json, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(sys.argv[1]); D = ROOT / "data"
P = {p["product_id"]: p for p in json.load(open(D / "products.full.json"))}
I = json.load(open(D / "interactions.full.json")); RV = json.load(open(D / "reviews.full.json")); H = json.load(open(D / "hidden_truth.json"))
U = {u["user_id"]: u for u in json.load(open(D / "users.json"))}
src = open(Path(__file__).parent / "gen_v5.py").read(); ns = {}
exec(src.split("products = []; pid_n = Counter()")[0].replace("ROOT = Path(sys.argv[1]); ", "ROOT=None; "), ns)
exec("def evaluate" + src.split("def evaluate")[1].split("# ---------- shoppers ----------")[0], ns)
evaluate, ok_all = ns["evaluate"], ns["ok_all"]
LET = ["S", "M", "L", "XL", "XXL"]
MAIN = {"bottom": ("허리", "허리단면"), "top": ("가슴", "가슴단면")}; SEC = {"bottom": ("허벅지", "허벅지단면"), "top": ("어깨", "어깨너비")}
byu = defaultdict(list)
for i in I: byu[i["user_id"]].append(i)
rv_by = defaultdict(list)
for r in RV: rv_by[r["product_id"]].append(r)
cur = [p for p in P.values() if p["status"] == "on_sale"]
vis = lambda i: not i.get("_feedback_missing")


def sources(uid, p):
    cat = p["category"]; mpart, mkey = MAIN[cat]; spart, skey = SEC[cat]
    hist = [i for i in byu[uid] if P[i["product_id"]]["category"] == cat]
    out = {}
    oks = [i["selected_size"] for i in hist if vis(i) and i["fit_feedback"] == "정사이즈" and i["selected_size"] in LET]
    if oks and p["sizes"][0] == "S":
        lab = Counter(oks).most_common(1)[0][0]; out["label"] = {lab}
    ev = []
    for i in hist:
        q = P[i["product_id"]]
        if not vis(i) or q["_banding"] or p["_banding"] or (cat == "top" and q["fit"] != p["fit"]): continue
        m = i["size_measure"][mkey]
        if i["fit_feedback"] == "정사이즈": ev.append((m, "ok"))
        elif i["fit_part"] == mpart: ev.append((m, "small" if i["fit_feedback"] == "작아요" else "big"))
    ok = [m for m, l in ev if l == "ok"]
    if ok:
        lo, hi = min(ok), max(ok)
        sure = {s for s in p["sizes"] if lo <= p["size_chart"][s][mkey] <= hi}
        near = min(p["sizes"], key=lambda s: min(abs(p["size_chart"][s][mkey] - m) for m in ok))
        out["measure"] = sure or {near}
    tight_sec = [i["size_measure"][skey] for i in hist if vis(i) and i["fit_feedback"] == "작아요" and i["fit_part"] == spart and not (cat == "top" and P[i["product_id"]]["fit"] == "oversized")]
    if tight_sec and "measure" in out:
        bad = {s for s in out["measure"] if p["size_chart"][s][skey] <= max(tight_sec) and not (cat == "top" and p["fit"] == "oversized")}
        if bad: out["part_tight"] = bad
    b = U[uid]["profile"]
    sim = [r for r in rv_by[p["product_id"]] if r["reviewer"]["height_cm"] is not None and abs(r["reviewer"]["height_cm"] - b["height_cm"]) <= 4 and abs(r["reviewer"]["weight_kg"] - b["weight_kg"]) <= 5]
    if sim:
        good = Counter(r["reviewer"]["selected_size"] for r in sim if r["size_survey"] == "정사이즈")
        if good: out["similar"] = {good.most_common(1)[0][0]}
    adv = Counter(r["_facts"]["advice"] for r in rv_by[p["product_id"]] if r["_facts"].get("advice"))
    if adv: out["advice"] = adv.most_common(1)[0][0]
    return out


TYPES = defaultdict(list)
for uid in byu:
    hb = H["users"][uid]
    for p in cur:
        s = sources(uid, p)
        truth = [z for z in p["sizes"] if ok_all(evaluate(hb["body"], p, z, hb["pref"]))]
        main_truth = [z for z in p["sizes"] if evaluate(hb["body"], p, z, hb["pref"])[MAIN[p["category"]][0]] == "정사이즈"]
        if not main_truth: continue
        L, M, S = s.get("label"), s.get("measure"), s.get("similar")
        row = (uid, p["product_id"], {k: (sorted(v) if isinstance(v, set) else v) for k, v in s.items()}, truth)
        if L and M and not (L & M): TYPES["T1 평소 라벨 ↔ 이력 실측"].append(row)
        if M and S and not (M & S): TYPES["T2 이력 실측 ↔ 비슷한 체형 리뷰"].append(row)
        if L and S and not (L & S) and not M: TYPES["T3 평소 라벨 ↔ 비슷한 체형 리뷰 (실측 근거 없음)"].append(row)
        if s.get("advice") and M and (L is None or L & M):
            # advice points away from what the user's own evidence says
            TYPES["T4 리뷰 조언 ↔ 본인 근거"].append(row)
        if s.get("part_tight"): TYPES["T5 주부위 ↔ 다른 부위 (허벅지/어깨)"].append(row)
        if L and M and S and (L & M & S) and set(truth) & L: TYPES["CTRL 모든 근거 일치"].append(row)
rep = {}
for k in sorted(TYPES):
    v = TYPES[k]; users = len({r[0] for r in v})
    rep[k] = {"pairs": len(v), "users": users, "examples": [{"user": a, "product": b, "sources": c, "truth": d} for a, b, c, d in v[:5]]}
    print(f"{k}: {len(v)}쌍 / 사용자 {users}명")
    for a, b, c, d in v[:3]: print("     ", a, b, P[b]["brand"], P[b]["name"], c, "→ 숨은 정답", d)
json.dump(rep, open(ROOT / "results" / "conflict_pairs_v5.json", "w"), ensure_ascii=False, indent=1)
