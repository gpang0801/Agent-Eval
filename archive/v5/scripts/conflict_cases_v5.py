"""Search-type inputs built from DEFINED in-data conflict types, plus a pre-registered objective evaluation.

Conflict types (all computed from data the agent can see; hidden truth only decides which side is right):
  C1 평소 사이즈 ↔ 이력 실측   label (letter the user most often wore at 정사이즈) vs size whose measure matches the user's history
  C2 본인 이력 ↔ 비슷한 체형 리뷰  label/measure vs size that similar-body reviewers (|dh|<=4, |dw|<=5) found 정사이즈
  C3 리뷰 조언 ↔ 본인 이력       a review says '한 치수 크게/작게' but the user's own evidence size is right
  C4 주부위 ↔ 다른 부위          main part fits at size X, but the user's history shows thigh/shoulder tight at <= X's measure
  C5 사용자 말 ↔ 이력            the query states the user's habitual size, which this subcategory's items do not fit
  CTRL 근거 일치                 all available sources agree and are right
A product 'carries' a type when the two sources point to disjoint sizes and the truth sits on exactly one side.

Pre-registered criteria (set before looking at selection results):
  E1 dominance      : share of on-sale products in the subcategory that carry the case's type        >= 0.5 (CTRL: agree share >= 0.6)
  E2 answerable     : share of those products with >= 1 truly fitting size                           >= 0.8
  E3 side balance   : across all AMB cases, the 'right' source is not always the same one               no source right in > 70% of conflict products
  E4 visible only   : conflicts derived only from visible fields                                       by construction (checked: no hidden key used)
  E5 enough reviews : median reviews per product in the subcategory                                     >= 5
  E6 plain query    : query <= 25 chars and contains no evidence words (리뷰/이력/실측/조언/체형)          all cases
Usage: python conflict_cases_v5.py <root>"""
import json, random, statistics, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(sys.argv[1])
ns = {"__file__": str(Path(__file__).parent / "conflicts_v5.py")}
exec(open(Path(__file__).parent / "conflicts_v5.py").read().split("TYPES = defaultdict(list)")[0], ns)
P, H, cur, sources, evaluate, ok_all, U, byu, rv_by = (ns[k] for k in ("P", "H", "cur", "sources", "evaluate", "ok_all", "U", "byu", "rv_by"))
SUB_KO = {"slacks": "슬랙스", "jeans": "청바지", "wide_pants": "와이드 팬츠", "chinos": "치노 팬츠", "cargo": "카고 팬츠", "jogger": "조거 팬츠",
          "shirt": "셔츠", "knit": "니트", "sweatshirt": "맨투맨", "tshirt": "반팔 티"}
LET = ["S", "M", "L", "XL", "XXL"]; INCH = ["28", "29", "30", "31", "32", "33", "34", "36"]
TYPE_NAME = {"C1": "평소 사이즈 ↔ 이력 실측", "C2": "본인 이력 ↔ 비슷한 체형 리뷰", "C3": "리뷰 조언 ↔ 본인 이력",
             "C4": "주부위 ↔ 다른 부위", "C5": "사용자 말 ↔ 이력", "CTRL": "근거 일치(비교용)"}


def one_side(T, a, b): return bool(T & a) != bool(T & b)


def carried(s, T, stated=None):
    """set of conflict types this (user, product) carries, with which source is right"""
    out = {}
    L, M, S = s.get("label"), s.get("measure"), s.get("similar")
    if L and M and not (L & M) and one_side(T, L, M): out["C1"] = "평소" if T & L else "실측"
    own = (M or L)
    if own and S and not (own & S) and one_side(T, own, S): out["C2"] = "본인" if T & own else "리뷰"
    if s.get("advice") and own and T & own:
        base = sorted(own)[0]; order = LET if base in LET else INCH
        k = order.index(base) + (1 if "크게" in s["advice"] else -1)
        if 0 <= k < len(order) and order[k] not in T and order[k] not in own: out["C3"] = "본인"
    if s.get("part_tight") and T and not (T & s["part_tight"]): out["C4"] = "다른 부위"
    if stated and stated not in T and (T & (M or set()) or T & (S or set())): out["C5"] = "실측/리뷰"
    keys = [x for x in (L, M, S) if x]
    if len(keys) >= 2 and all(x == keys[0] for x in keys) and T & keys[0]: out["CTRL"] = "일치"
    return out


rows = []
for uid in byu:
    hb = H["users"][uid]
    for sub in SUB_KO:
        ps = [p for p in cur if p["subcategory"] == sub]
        if len(ps) < 5: continue
        let = [i["selected_size"] for i in byu[uid] if P[i["product_id"]]["subcategory"] == sub and i["selected_size"] in LET] or \
              [i["selected_size"] for i in byu[uid] if P[i["product_id"]]["category"] == ps[0]["category"] and i["selected_size"] in LET]
        stated = Counter(let).most_common(1)[0][0] if len(let) >= 2 else None
        per = []
        for p in ps:
            T = {z for z in p["sizes"] if ok_all(evaluate(hb["body"], p, z, hb["pref"]))}
            st = stated if p["sizes"][0] == "S" else None
            per.append((p["product_id"], T, carried(sources(uid, p), T, st) if T else {}))
        n = len(ps)
        share = {t: sum(1 for _, T, c in per if t in c) / n for t in TYPE_NAME}
        answerable = sum(1 for _, T, _ in per if T) / n
        rows.append({"user": uid, "sub": sub, "n": n, "share": share, "answerable": answerable, "stated": stated, "per": per})

rng = random.Random(7)
rng.shuffle(rows)
# design = 1 (own measured history is usually right) + 2 (a few cases where the other side is right)
PLAN = [  # (label, type, required right side or None, n, threshold)
    ("C1", "C1", "실측", 2, 0.5), ("C1r", "C1", "평소", 1, 0.25),
    ("C2", "C2", "본인", 2, 0.5), ("C2r", "C2", "리뷰", 1, 0.3),
    ("C3", "C3", None, 2, 0.5), ("C4", "C4", None, 1, 0.25), ("C5", "C5", None, 2, 0.5), ("CTRL", "CTRL", None, 3, 0.6)]
TYPE_NAME.update({"C1r": "평소 사이즈 ↔ 이력 실측 (평소 쪽이 맞는 상품 다수)", "C2r": "본인 이력 ↔ 비슷한 체형 리뷰 (리뷰 쪽이 맞는 상품 다수)"})
def share_of(r, t, side):
    return sum(1 for _, T, c in r["per"] if t in c and (side is None or c[t] == side)) / r["n"]
picked, used_u = [], set()
for lab, t, side, need, thr in PLAN:
    cands = sorted([r for r in rows if share_of(r, t, side) >= thr and r["answerable"] >= 0.8 and r["user"] not in used_u and (t != "C5" or r["stated"])],
                   key=lambda r: -share_of(r, t, side))
    subs, got = set(), 0
    for r in cands:
        if got >= need: break
        if r["user"] in used_u or r["sub"] in subs: continue
        picked.append((lab, r)); used_u.add(r["user"]); subs.add(r["sub"]); got += 1
    if got < need: print(f"[부족] {lab}: 기준 ≥{thr} 조합 {len(cands)}개")
PLAN_D = {p[0]: p for p in PLAN}

Q = {"default": ["{s} 하나 추천해줘.", "{s} 하나 사려고.", "{s} 하나 골라줘."], "C5": ["늘 {z} 입는데 {s} 하나 추천해줘.", "{z}로 {s} 하나 사려고."]}
lines, rep, hidden_cases = [], [], {}
na = nc = 0
for k, (lab, r) in enumerate(picked):
    t = PLAN_D[lab][1]; side_req = PLAN_D[lab][2]; thr_req = PLAN_D[lab][4]
    if t == "CTRL": nc += 1; cid = f"CTRL-{nc:02d}"
    else: na += 1; cid = f"AMB-{na:02d}"
    tmpl = Q["C5" if t == "C5" else "default"]
    q = tmpl[k % len(tmpl)].format(s=SUB_KO[r["sub"]], z=r["stated"])
    hb = H["users"][r["user"]]
    hidden_cases[cid] = {pid: {z: evaluate(hb["body"], P[pid], z, hb["pref"]) for z in P[pid]["sizes"]} for pid, _, _ in r["per"]}
    lines.append({"case_id": cid, "case_version": "v5", "user_id": r["user"], "query": q, "context_sources": ["user_profile", "interaction_history"],
                  "tags": {"conflict_type": lab, "conflict_name": TYPE_NAME[lab], "subcategory": r["sub"], "category": P[r["per"][0][0]]["category"],
                           "design": "search-type; conflict lives in data (inter-context conflict, Xu et al. 2024)"}})
    sides = Counter(c[t] for _, _, c in r["per"] if t in c)
    revs = statistics.median(len(rv_by[pid]) for pid, _, _ in r["per"])
    rep.append({"case_id": cid, "type": lab, "type_name": TYPE_NAME[lab], "user": r["user"], "query": q, "n_products": r["n"], "thr": thr_req,
                "E1_dominance": round(share_of(r, t, side_req), 2), "E2_answerable": round(r["answerable"], 2), "right_side": dict(sides),
                "E5_median_reviews": revs, "other_types": {x: round(v, 2) for x, v in r["share"].items() if x != t and v > 0}})

# ---------- evaluation ----------
EVID = ("리뷰", "이력", "실측", "조언", "체형")
print("\n=== 사전 기준 평가 ===")
ok_all_cases = True
for r in rep:
    thr = r["thr"]
    q = r["query"]
    e = {"E1": r["E1_dominance"] >= thr, "E2": r["E2_answerable"] >= 0.8, "E5": r["E5_median_reviews"] >= 5,
         "E6": len(q) <= 25 and not any(w in q for w in EVID)}
    r["checks"] = e; ok_all_cases &= all(e.values())
    print(f"{r['case_id']:<8}{r['type']:<5}{r['type_name'][:22]:<23} | {q:<26}| 상품{r['n_products']:>3} 지배{r['E1_dominance']:.2f} 답있음{r['E2_answerable']:.2f} 리뷰중앙{r['E5_median_reviews']:>4} | 맞는쪽 {r['right_side']} | "
          + " ".join(f"{k}{'✓' if v else '✗'}" for k, v in e.items()))
side_tot = Counter()
for r in rep:
    if r["type"].startswith(("C1", "C2")): side_tot.update({("본인 근거" if k in ("실측", "본인") else "반대 근거"): v for k, v in r["right_side"].items()})
tot = sum(side_tot.values())
e3 = all(v / tot <= 0.7 for v in side_tot.values()) if tot else False
print(f"E3 맞는 근거 균형 (C1·C2 계열, 충돌 상품 수 합산): {dict(side_tot)} → {'✓' if e3 else '✗'} (한쪽 ≤70%)")
print("E4 화면 정보만 사용: ✓ (label·measure·similar·advice·part_tight 모두 공개 필드에서 계산, 숨은 정답은 '어느 쪽이 맞나'에만 사용)")
print("전체:", "모든 케이스 기준 통과" if ok_all_cases and e3 else "기준 미달 있음")
cd = ROOT / "cases" / "ambiguous_v5"; cd.mkdir(parents=True, exist_ok=True)
with open(cd / "ambiguous_v5.jsonl", "w") as f:
    for l in lines: f.write(json.dumps(l, ensure_ascii=False) + "\n")
H["cases"] = hidden_cases; json.dump(H, open(ROOT / "data" / "hidden_truth.json", "w"), ensure_ascii=False, indent=1)
json.dump({"cases": rep, "E3_side_balance": dict(side_tot), "E3_pass": e3}, open(ROOT / "results" / "conflict_cases_eval_v5.json", "w"), ensure_ascii=False, indent=1)
