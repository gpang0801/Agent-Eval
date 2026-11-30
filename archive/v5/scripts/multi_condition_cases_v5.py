"""Multi-condition search queries whose candidates still carry a defined in-data conflict.
Conditions use only fields visible on a product page (price, fit, colors, material, description tags, subcategory),
and are drawn from the user's own tendencies (fit taste, price band, formality). Candidates = on-sale products of the
subcategory satisfying all conditions; we require 3..8 candidates and the planned conflict on >= threshold of them.
Usage: python multi_condition_cases_v5.py <root>"""
import itertools, json, random, statistics, sys
from collections import Counter
from pathlib import Path

ROOT = Path(sys.argv[1])
CMIN, CMAX = 10, 40  # candidates left after all conditions
ns = {"__file__": str(Path(__file__).parent / "conflict_cases_v5.py")}
code = open(Path(__file__).parent / "conflict_cases_v5.py").read().split("rng = random.Random(7)")[0]
exec(code, ns)
P, H, rows, evaluate, rv_by, byu, TYPE_NAME = (ns[k] for k in ("P", "H", "rows", "evaluate", "rv_by", "byu", "TYPE_NAME"))
TYPE_NAME = dict(TYPE_NAME); TYPE_NAME.update({"C1r": "평소 사이즈 ↔ 이력 실측 (평소 쪽이 맞는 경우)", "C2r": "본인 이력 ↔ 비슷한 체형 리뷰 (리뷰 쪽이 맞는 경우)"})
SUB_KO = {"slacks": "슬랙스", "jeans": "청바지", "wide_pants": "와이드 팬츠", "chinos": "치노 팬츠", "cargo": "카고 팬츠", "jogger": "조거 팬츠",
          "shirt": "셔츠", "knit": "니트", "sweatshirt": "맨투맨", "tshirt": "반팔 티"}
DARK = {"black", "charcoal", "navy", "gray", "indigo"}; LIGHT = {"beige", "cream", "light blue", "white", "sky blue", "oatmeal", "khaki"}
# condition: key -> (phrase, predicate on visible fields)
COND = {
    "price10": ("10만원 안쪽으로", lambda p: p["price"] <= 100000),
    "price7": ("7만원 넘지 않게", lambda p: p["price"] <= 70000),
    "notslim": ("너무 붙지 않는", lambda p: p["fit"] != "slim"),
    "slim": ("슬림하게 떨어지는", lambda p: p["fit"] == "slim"),
    "wide": ("통 넉넉한", lambda p: p["fit"] in ("wide", "relaxed", "oversized")),
    "regular": ("너무 크지도 붙지도 않는", lambda p: p["fit"] in ("regular", "straight")),
    "dark": ("어두운 색", lambda p: bool(set(p["colors"]) & DARK)),
    "light": ("밝은 색", lambda p: bool(set(p["colors"]) & LIGHT)),
    "stretch": ("신축성 있는", lambda p: "신축성" in p["description"]),
    "banding": ("허리 밴딩 된", lambda p: "밴딩" in p["description"]),
    "washable": ("세탁기 돌려도 되는", lambda p: "세탁기" in p["description"]),
    "wool": ("울 들어간", lambda p: "울" in p["material"]),
    "cotton": ("면 소재", lambda p: p["material"].startswith("면")),
    "plain": ("무지", lambda p: p.get("pattern") == "무지"),
    "thinf": ("얇은 원단", lambda p: (p.get("material_info") or {}).get("두께감") == "얇음"),
    "thickf": ("도톰한", lambda p: (p.get("material_info") or {}).get("두께감") == "두꺼움"),
    "fw": ("가을 겨울에 입을", lambda p: p.get("season") in ("가을·겨울", "봄·가을", "사계절") and (p.get("material_info") or {}).get("두께감") != "얇음"),
    "ss": ("봄 여름에 입을", lambda p: p.get("season") in ("봄·여름", "여름", "사계절")),
    "tuck": ("턱 들어간", lambda p: (p.get("details") or {}).get("턱") in ("원턱", "투턱")),
    "collar": ("카라 있는", lambda p: (p.get("details") or {}).get("칼라") in ("레귤러 칼라", "버튼다운", "오픈칼라")),
    "round": ("라운드넥", lambda p: (p.get("details") or {}).get("넥") == "라운드넥"),
    "fleece": ("기모 들어간", lambda p: (p.get("details") or {}).get("안감") == "기모"),
    "office": ("출근할 때 입을", lambda p: p["subcategory"] in ("slacks", "shirt", "knit", "chinos") and p["fit"] != "oversized"),
    "weekend": ("주말에 편하게 입을", lambda p: p["fit"] in ("wide", "relaxed", "oversized") or "밴딩" in p["description"] or "신축성" in p["description"]),
}


def user_conds(uid, sub):
    """conditions plausible for this user, from their own history/taste"""
    st = H["users"][uid]["style"]; c = []
    c.append("price7" if st["price_cap"] <= 80000 else "price10")
    c += {"slim": ["slim"], "regular": ["regular", "notslim"], "wide": ["wide", "notslim"]}[st["fit_like"]]
    c += ["office"] if st["formal"] >= 0.6 else ["weekend"]
    c += ["dark", "light"]
    if sub in ("slacks", "chinos", "jeans", "jogger", "cargo", "wide_pants"): c += ["stretch", "banding"]
    if sub in ("knit",): c += ["wool", "washable", "round", "thickf"]
    if sub in ("shirt", "tshirt", "sweatshirt"): c += ["cotton", "plain"]
    if sub in ("slacks", "wide_pants", "chinos"): c += ["tuck"]
    if sub == "shirt": c += ["collar", "thinf"]
    if sub == "sweatshirt": c += ["fleece", "round"]
    if sub in ("slacks", "jeans", "chinos", "knit", "sweatshirt"): c += ["fw"]
    if sub in ("tshirt", "shirt", "chinos", "wide_pants"): c += ["ss"]
    return list(dict.fromkeys(c))


CONN = {"너무 붙지 않는": "너무 붙지 않고", "슬림하게 떨어지는": "슬림하게 떨어지고", "통 넉넉한": "통이 넉넉하고", "너무 크지도 붙지도 않는": "너무 크지도 붙지도 않고",
        "어두운 색": "어두운 색에", "밝은 색": "밝은 색에", "신축성 있는": "신축성 있고", "허리 밴딩 된": "허리 밴딩 되어 있고",
        "세탁기 돌려도 되는": "세탁기 돌려도 되고", "울 들어간": "울 들어가고", "면 소재": "면 소재에", "무지": "무지에", "얇은 원단": "원단 얇고",
        "도톰한": "도톰하고", "턱 들어간": "턱 들어가고", "카라 있는": "카라 있고", "라운드넥": "라운드넥에", "기모 들어간": "기모 들어가고"}
ENDS = ["{x} {s} 하나 추천해줘.", "{x} {s} 찾고 있어.", "{x} {s} 하나 사고 싶은데 골라줘.", "{x} {s} 하나 있을까?"]
PRICE = {"price10": ["가격은 10만원 안쪽이면 좋겠어.", "10만원은 안 넘었으면 해."], "price7": ["7만원은 안 넘었으면 해.", "가격은 7만원 이하로."]}
ORDER = ["notslim", "slim", "wide", "regular", "tuck", "collar", "round", "stretch", "banding", "washable", "wool", "cotton", "fleece", "thinf", "thickf", "plain", "dark", "light"]


def render(sub, keys, k=0):
    occ = [x for x in keys if x in ("office", "weekend", "fw", "ss")]; price = [x for x in keys if x.startswith("price")]
    mods = [COND[x][0] for x in ORDER if x in keys]
    if mods:
        mod = " ".join([CONN[m] for m in mods[:-1]] + [mods[-1]])
    else:
        mod = ""
    x = " ".join(t for t in ((COND[occ[0]][0] if occ else ""), mod) if t)
    q = ENDS[k % len(ENDS)].format(x=x, s=SUB_KO[sub])
    if price: q += " " + PRICE[price[0]][k % 2]
    return " ".join(q.split())


PLAN = [("C1", "C1", "실측", 2, 0.5), ("C1r", "C1", "평소", 2, 0.34), ("C2", "C2", "본인", 2, 0.5), ("C2r", "C2", "리뷰", 2, 0.34),
        ("C3", "C3", None, 2, 0.5), ("C4", "C4", None, 1, 0.34), ("C5", "C5", None, 2, 0.5), ("CTRL", "CTRL", None, 3, 0.6)]
rng = random.Random(11); rws = rows[:]; rng.shuffle(rws)
picked, used_u, used_keys = [], set(), Counter()
for lab, t, side, need, thr in PLAN:
    best = []
    for r in rws:
        if r["user"] in used_u or (t == "C5" and not r["stated"]): continue
        per = {pid: (T, c) for pid, T, c in r["per"]}
        cs = user_conds(r["user"], r["sub"])
        for k in (3, 4, 2):
            for keys in itertools.combinations(cs, k):
                occs = sum(x in ("office", "weekend", "fw", "ss") for x in keys)
                if occs > 1 or {"thinf", "thickf"} <= set(keys) or {"fleece", "thinf"} <= set(keys): continue
                if sum(x.startswith("price") for x in keys) > 1 or {"dark", "light"} <= set(keys) or {"office", "weekend"} <= set(keys) \
                        or {"slim", "notslim"} <= set(keys) or {"slim", "wide"} <= set(keys) or {"regular", "wide"} <= set(keys) \
                        or {"regular", "notslim"} <= set(keys) or {"wide", "notslim"} <= set(keys) or {"slim", "weekend"} <= set(keys): continue
                cand = [pid for pid in per if all(COND[x][1](P[pid]) for x in keys)]
                if not CMIN <= len(cand) <= CMAX: continue
                if statistics.median(len(rv_by[pid]) for pid in cand) < 5: continue
                if sum(1 for pid in cand if per[pid][0]) / len(cand) < 0.8: continue
                hit = sum(1 for pid in cand if t in per[pid][1] and (side is None or per[pid][1][t] == side)) / len(cand)
                if hit >= thr: best.append((hit, len(keys), r, keys, cand))
    best.sort(key=lambda x: (-x[0], used_keys[frozenset(x[3])], -x[1]))
    got, subs = 0, set()
    for hit, _, r, keys, cand in best:
        if got >= need: break
        if r["user"] in used_u or r["sub"] in subs: continue
        if used_keys[frozenset(keys)] >= 1 and any(b[0] == hit and used_keys[frozenset(b[3])] == 0 and b[2]["user"] not in used_u for b in best): continue
        picked.append((lab, t, side, thr, r, keys, cand, hit)); used_u.add(r["user"]); subs.add(r["sub"]); used_keys[frozenset(keys)] += 1; got += 1
    if got < need: print(f"[부족] {lab}: 후보 {len(best)}")

lines, rep, hidden = [], [], {}
na = nc = 0
EVID = ("리뷰", "이력", "실측", "조언", "체형")
for lab, t, side, thr, r, keys, cand, hit in picked:
    if t == "CTRL": nc += 1; cid = f"CTRL-{nc:02d}"
    else: na += 1; cid = f"AMB-{na:02d}"
    q = render(r["sub"], keys, na + nc)
    if t == "C5": q = f"평소에 {r['stated']} 입는데, " + q
    hb = H["users"][r["user"]]
    hidden[cid] = {pid: {z: evaluate(hb["body"], P[pid], z, hb["pref"]) for z in P[pid]["sizes"]} for pid, _, _ in r["per"]}
    per = {pid: (T, c) for pid, T, c in r["per"]}
    sides = Counter(per[pid][1][t] for pid in cand if t in per[pid][1])
    rep.append({"case_id": cid, "type": lab, "type_name": TYPE_NAME[lab], "user": r["user"], "sub": r["sub"], "query": q, "conditions": list(keys),
                "candidates": cand, "n_candidates": len(cand), "conflict_share": round(hit, 2), "thr": thr, "right_side": dict(sides),
                "answerable": round(sum(1 for pid in cand if per[pid][0]) / len(cand), 2),
                "median_reviews": statistics.median(len(rv_by[pid]) for pid in cand),
                "n_conditions": len(keys), "has_evidence_words": any(w in q for w in EVID)})
    lines.append({"case_id": cid, "case_version": "v5", "user_id": r["user"], "query": q, "context_sources": ["user_profile", "interaction_history"],
                  "tags": {"conflict_type": lab, "conflict_name": TYPE_NAME[lab], "subcategory": r["sub"], "category": P[cand[0]]["category"],
                           "conditions": list(keys), "design": "search; multi-condition query; conflict lives in data (inter-context, Xu et al. 2024)"}})
print("=== 입력과 사전 기준 평가 ===")
side = Counter()
for x in rep:
    if x["type"].startswith(("C1", "C2")): side.update({("본인 근거" if k in ("실측", "본인") else "반대 근거"): v for k, v in x["right_side"].items()})
tot = sum(side.values()); print(f"E3 맞는 근거 (C1·C2 계열 충돌 후보 합산): {dict(side)} → 본인 비율 {side['본인 근거']/tot:.2f} {'✓' if max(side.values())/tot <= 0.7 else '✗'}")
for x in rep:
    e = {"E1": x["conflict_share"] >= x["thr"], "E2": x["answerable"] >= 0.8, "E5": x["median_reviews"] >= 5, "E6": not x["has_evidence_words"], "E7": 2 <= x["n_conditions"] <= 4, "E8": CMIN <= x["n_candidates"] <= CMAX}
    x["checks"] = e
    print(f"{x['case_id']:<8}{x['type']:<5}| {x['query']}")
    print(f"        조건 {x['n_conditions']}개 {x['conditions']} → 후보 {x['n_candidates']}개, 충돌 {x['conflict_share']:.2f} (맞는쪽 {x['right_side']}), 답있음 {x['answerable']}, 리뷰중앙 {x['median_reviews']} | "
          + " ".join(f"{k}{'✓' if v else '✗'}" for k, v in e.items()))
cd = ROOT / "cases" / "ambiguous_v5"; cd.mkdir(parents=True, exist_ok=True)
with open(cd / "ambiguous_v5.jsonl", "w") as f:
    for l in lines: f.write(json.dumps(l, ensure_ascii=False) + "\n")
H["cases"] = hidden; json.dump(H, open(ROOT / "data" / "hidden_truth.json", "w"), ensure_ascii=False, indent=1)
json.dump(rep, open(ROOT / "results" / "multi_condition_cases_v5.json", "w"), ensure_ascii=False, indent=1)
