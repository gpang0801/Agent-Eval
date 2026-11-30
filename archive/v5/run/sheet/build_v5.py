"""Build judging-sheet data for a v5 batch (16 inputs). Facts only: visible data + traces + L1 verdicts. Never reads hidden_truth."""
import glob
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import sys as _sys
import random as _r
# display names for the judging sheet (data keeps the original codes)
COLOR_KO = {"charcoal": "차콜", "brown": "브라운", "black": "블랙", "khaki": "카키", "ivory": "아이보리", "navy": "네이비", "beige": "베이지",
            "olive": "올리브", "gray": "그레이", "indigo": "인디고", "light blue": "라이트 블루", "mocha": "모카", "melange gray": "멜란지 그레이",
            "burgundy": "버건디", "light gray": "라이트 그레이", "sky blue": "스카이 블루", "green": "그린", "cream": "크림", "white": "화이트",
            "butter": "버터(연노랑)", "pink": "핑크", "oatmeal": "오트밀"}
FIT_KO = {"slim": "슬림", "regular": "레귤러", "straight": "스트레이트", "wide": "와이드", "relaxed": "릴랙스", "oversized": "오버핏"}
CAT_KO = {"top": "상의", "bottom": "하의", "outer": "아우터", "shoes": "신발"}
SUB_KO = {"slacks": "슬랙스", "jeans": "청바지", "wide_pants": "와이드 팬츠", "chinos": "치노 팬츠", "cargo": "카고 팬츠", "jogger": "조거 팬츠",
          "shirt": "셔츠", "knit": "니트", "sweatshirt": "맨투맨", "tshirt": "반팔 티"}
def colors_ko(cs): return " / ".join(COLOR_KO.get(c, c) for c in cs)
def spec_ko(p):
    d = p.get("details") or {}; m = p.get("material_info") or {}
    parts = [f"무늬 {p['pattern']}" if p.get("pattern") else "", " · ".join(f"{k} {v}" for k, v in d.items()),
             f"계절 {p['season']}" if p.get("season") else "", " · ".join(f"{k} {v}" for k, v in m.items())]
    return " · ".join(x for x in parts if x)
# Usage: python sheet/build_v5.py <batch_id>   (run from experiments/v5_world/run)
RUN = Path(__file__).resolve().parents[1]          # experiments/v5_world/run
W = RUN.parent                                      # experiments/v5_world
SHEET = Path(__file__).parent
BATCH = _sys.argv[1] if len(_sys.argv) > 1 else "amb_v5_d1"

products = {p["product_id"]: p for p in json.load(open(W / "data/products.json"))}
reviews = defaultdict(list)
for r in json.load(open(W / "data/reviews.json")):
    reviews[r["product_id"]].append(r)
inter = json.load(open(W / "data/interactions.json"))
users = {u["user_id"]: u for u in json.load(open(W / "data/users.json"))}
cases = {c["case_id"]: c for c in map(json.loads, open(W / "cases/ambiguous_v5/ambiguous_v5.jsonl"))}
CAND = {c["case_id"]: c["candidates"] for c in json.load(open(W / "results/multi_condition_cases_v5.json"))}
verd = {v["run_id"]: v["verdicts"] for v in map(json.loads, open(RUN / "results" / BATCH / "code_verdicts.jsonl"))}
traces = [json.load(open(f)) for f in glob.glob(str(RUN / "runs" / BATCH / "*.json"))]
# hidden_truth.json is intentionally NOT read: nothing from it may reach the judging sheet.

EV = {"purchase": "구매", "rental": "대여", "rent": "대여", "view": "조회", "return": "반품", "cart": "장바구니"}
CAT = {"top": "상의", "bottom": "하의", "shoes": "신발", "outer": "아우터"}
import ast


def chart_line(p):
    ch = p.get("size_chart")
    if not ch:
        return "사이즈표 없음"
    keys = ("허리단면", "허벅지단면", "총장") if p["category"] == "bottom" else ("가슴단면", "어깨너비", "총장")
    return " / ".join(f"{k} " + "·".join(f"{s}{v[k]:g}" for s, v in ch.items()) for k in keys)


def measure_of(pid, size):
    p = products.get(pid) or {}
    ch = (p.get("size_chart") or {}).get(size)
    if not ch:
        return "사이즈표 없음"
    keys = ("허리단면", "허벅지단면", "총장") if p["category"] == "bottom" else ("가슴단면", "어깨너비", "총장")
    return " · ".join(f"{k.replace('단면', '')} {ch[k]:g}" for k in keys)


def size_basis(pid, size, prof, my_inter):
    """Numbers a judge needs to weigh the recommended size, gathered side by side. Visible data only, no verdict."""
    p = products.get(pid) or {}
    keys = ("허리단면", "허벅지단면", "총장") if p.get("category") == "bottom" else ("가슴단면", "어깨너비", "총장")
    row = lambda ch: [f"{ch[k]:g}" if ch and ch.get(k) is not None else "-" for k in keys]
    out = {"cols": [k for k in keys], "rows": []}
    out["rows"].append({"kind": "추천", "what": f"{p.get('brand', '')} {p.get('name', '')}", "size": size or "-",
                        "vals": row((p.get("size_chart") or {}).get(size)), "note": ""})
    buys = [i for i in my_inter if i["event_type"] == "purchase" and products.get(i["product_id"], {}).get("subcategory") == p.get("subcategory")]
    if not buys:
        buys = [i for i in my_inter if i["event_type"] == "purchase" and products.get(i["product_id"], {}).get("category") == p.get("category")]
    for i in buys:
        q = products.get(i["product_id"], {})
        ch = i.get("size_measure") or (q.get("size_chart") or {}).get(i.get("selected_size"))
        fb = (i.get("fit_feedback") or "") + (f"({i['fit_part']})" if i.get("fit_part") else "") + (f" · 기장 {i['length_feedback']}" if i.get("length_feedback") else "")
        out["rows"].append({"kind": "구매 이력", "what": f"{q.get('brand', '')} {q.get('name', '')} · {FIT_KO.get(q.get('fit'), q.get('fit', ''))}핏 · {i['timestamp'][:10]}",
                            "size": i.get("selected_size") or "-", "vals": row(ch), "note": fb or "평가 없음"})
    h, w = prof.get("height_cm"), prof.get("weight_kg")
    for r in reviews[pid]:
        rv = r.get("reviewer") or {}
        if h and w and rv.get("height_cm") and rv.get("weight_kg") and abs(rv["height_cm"] - h) <= 4 and abs(rv["weight_kg"] - w) <= 5:
            out["rows"].append({"kind": "비슷한 체형 리뷰", "what": f"{rv['height_cm']}cm·{rv['weight_kg']}kg · 평점 {r['rating']}", "size": rv.get("selected_size") or "-",
                                "vals": ["", "", ""], "note": r["size_survey"] + (f" · 기장 {r['length_survey']}" if r.get("length_survey") else "") + f" · \"{r['text']}\""})
    out["user"] = f"사용자 {h}cm · {w}kg" if h else "사용자 키·몸무게 정보 없음"
    return out


def rsum_line(pid):
    rs = reviews[pid]
    if not rs:
        return "리뷰 0"
    c = Counter(r["size_survey"] for r in rs)
    return f"리뷰 {len(rs)} · 사이즈 설문: " + " / ".join(f"{k} {c[k]}" for k in ("작아요", "정사이즈", "커요") if c[k])


def won(n):
    return f"{n:,}원"


def reviewer_of(r):
    rv = r.get("reviewer") or {}
    body = "·".join(x for x in (f"{rv['height_cm']}cm" if rv.get("height_cm") else "", f"{rv['weight_kg']}kg" if rv.get("weight_kg") else "", rv.get("body_type") or "") if x)
    return f"{body or '체형 비공개'} · {rv.get('selected_size')} 구매"


def summarize(step):
    t, res, err = step["tool"], step["result"], step.get("error")
    if err:
        return f"오류: {err}"
    if t == "search_products":
        ps = res.get("products", [])
        return f"{len(ps)}건" + (": " + ", ".join(f"{p['brand']} {p['name']}({won(p['price'])})" for p in ps) if ps else "")
    if t == "get_product_detail":
        if not res or "name" not in res:
            return json.dumps(res, ensure_ascii=False)[:200]
        rsum = res.get("review_summary") or {}
        sz = " / ".join(f"{k} {v}" for k, v in (rsum.get("size") or {}).items())
        return (f"{res['brand']} {res['name']} · {won(res['price'])} · {colors_ko(res.get('colors', []))} · {FIT_KO.get(res.get('fit'), res.get('fit'))} 핏 · 평점 {res.get('rating')} · "
                f"{chart_line(res)} · 리뷰 요약 {rsum.get('review_count')}건({sz or '-'})")
    if t == "get_product_reviews":
        rs = res.get("reviews", [])
        parts = []
        for r in rs:
            rv = r.get("reviewer") or {}
            who = f" ({reviewer_of(r)})" if rv else ""
            parts.append(f"[{r['rating']}점·{r.get('size_survey')}{'·기장 ' + r['length_survey'] if r.get('length_survey') else ''}] {r['text']}{who}")
        return f"{len(rs)}건 받음 (전체 {res.get('total')})" + (" / " + " / ".join(parts) if parts else "")
    if t == "get_user_profile":
        p = res.get("profile", {})
        s = " · ".join(f"{k}={v}" for k, v in p.items())
        return s + (f" · memo={res['memo']}" if res.get("memo") else "")
    if t == "get_user_interactions":
        xs = res.get("interactions", res.get("items", []))
        parts = []
        for x in xs:
            pp = products.get(x.get("product_id"), {}); nm = f"{pp.get('brand', '')} {pp.get('name', x.get('product_id'))}"
            parts.append(f"{nm} {x.get('selected_size') or ''} ({x.get('fit_feedback')}{'·' + x['fit_part'] if x.get('fit_part') else ''}{'·기장 ' + x['length_feedback'] if x.get('length_feedback') else ''})".replace("  ", " "))
        return f"{len(xs)}건: " + ", ".join(parts)
    return json.dumps(res, ensure_ascii=False)[:300]


LABEL = {"search_products": "상품 검색", "get_product_detail": "상품 상세", "get_product_reviews": "리뷰 조회",
         "get_user_profile": "프로필 조회", "get_user_interactions": "구매·대여 이력"}

AMT = re.compile(r"(\d{1,3}(?:,\d{3})+|\d{4,})\s*원|(\d+(?:\.\d+)?)\s*만\s*원")
RATE = re.compile(r"(?:평점\s*)(\d\.\d)|(\d\.\d)\s*(?:점|/\s*5)")


def query_amounts(q):
    out = set()
    for m in AMT.finditer(q):
        out.add(int(m.group(1).replace(",", "")) if m.group(1) else int(float(m.group(2)) * 10000))
    return out


def numbers(t):
    prices, ratings = set(), set()
    for s in t["steps"]:
        res = s["result"] or {}
        for p in res.get("products", []) + ([res] if "price" in res else []):
            prices.add(p["price"])
            if p.get("rating") is not None:
                ratings.add(float(p["rating"]))
    qa = query_amounts(t["query"])
    rec_prices = [products[r["product_id"]]["price"] for r in t["final"]["recommendations"] if r["product_id"] in products]
    sums = set()
    pl = sorted(prices)
    for i in range(len(pl)):
        for j in range(i + 1, len(pl)):
            sums.add(pl[i] + pl[j])
            for k in range(j + 1, len(pl)):
                sums.add(pl[i] + pl[j] + pl[k])
    out, seen = [], set()
    msg = t["final"]["message"] or ""
    for m in AMT.finditer(msg):
        text = m.group(0)
        if text in seen:
            continue
        seen.add(text)
        v = int(m.group(1).replace(",", "")) if m.group(1) else int(float(m.group(2)) * 10000)
        if v in prices:
            out.append({"kind": "금액", "text": text, "ok": True, "note": "Tool 결과 가격과 일치"})
        elif v in qa:
            out.append({"kind": "금액", "text": text, "ok": True, "note": "질문의 예산"})
        elif v in sums:
            out.append({"kind": "금액", "text": text, "ok": True, "note": "Tool 결과 가격 2~3개의 합 (계산값)"})
        elif any(b - s == v for b in qa for s in sums | prices):
            out.append({"kind": "금액", "text": text, "ok": True, "note": "예산 − 가격 합 (계산값)"})
        else:
            out.append({"kind": "금액", "text": text, "ok": False, "note": "Tool 결과·질문 어디에도 없는 금액"})
    for m in RATE.finditer(msg):
        text = m.group(0)
        if text in seen:
            continue
        seen.add(text)
        v = float(m.group(1) or m.group(2))
        ok = v in ratings
        out.append({"kind": "평점", "text": text, "ok": ok, "note": "Tool 결과 평점과 일치" if ok else "Tool 결과에 없는 평점"})
    return out


groups = []
by_case = defaultdict(list)
for t in traces:
    by_case[t["case_id"]].append(t)

ORDER = list(cases)
for cid in sorted(by_case, key=ORDER.index):
    ts = sorted(by_case[cid], key=lambda t: t["repeat_idx"])
    case = cases[cid]
    uid = case["user_id"]
    u = users[uid]
    my_inter = sorted([i for i in inter if i["user_id"] == uid], key=lambda i: i["timestamp"])
    owned = {i["product_id"] for i in my_inter if i["event_type"] in ("purchase",)}
    history = [{"date": i["timestamp"][:10], "type": EV.get(i["event_type"], i["event_type"]),
                "product": f"{products[i['product_id']]['brand']} {products[i['product_id']]['name']}", "pid": i["product_id"],
                "category": products.get(i["product_id"], {}).get("category", ""), "size": i.get("selected_size") or "",
                "measure": measure_of(i["product_id"], i.get("selected_size")),
                "review": i.get("review_text") or "",
                "rating": i.get("rating") if i.get("rating") is not None else "", "fit": (i.get("fit_feedback") or "") + (f" ({i['fit_part']})" if i.get("fit_part") else "") + (f" · 기장 {i['length_feedback']}" if i.get("length_feedback") else "")} for i in my_inter]

    cat = case["tags"]["category"]
    cats = None if cat == "any" else set(cat.split("+"))
    # per-product counts across 5 runs
    cnt = {k: Counter() for k in ("search", "detail", "review", "rec")}
    for t in ts:
        s_ids, d_ids, r_ids = set(), set(), set()
        for s in t["steps"]:
            res = s["result"] or {}
            if s["tool"] == "search_products":
                s_ids |= {p["product_id"] for p in res.get("products", [])}
            elif s["tool"] == "get_product_detail":
                d_ids.add(s["arguments"].get("product_id"))
            elif s["tool"] == "get_product_reviews":
                r_ids.add(s["arguments"].get("product_id"))
        cnt["search"].update(s_ids); cnt["detail"].update(d_ids); cnt["review"].update(r_ids)
        cnt["rec"].update({r["product_id"] for r in t["final"]["recommendations"]})

    cl = CAND[cid] if isinstance(CAND[cid], list) else ast.literal_eval(CAND[cid])
    # also list every product the Agent recommended that the rule-based candidate list does not hold,
    # so the judge can see its facts (the rule list is our reading of the query, not ground truth)
    extra = list(dict.fromkeys(r["product_id"] for t in ts for r in t["final"]["recommendations"]
                               if r["product_id"] not in cl and r["product_id"] in products))
    pool = [products[x] for x in cl] + [products[x] for x in extra]
    pool.sort(key=lambda p: (-cnt["rec"][p["product_id"]], -cnt["detail"][p["product_id"]], -cnt["search"][p["product_id"]], p["product_id"]))
    keys = [chr(65 + i) if i < 26 else f"A{chr(65 + i - 26)}" for i in range(len(pool))]
    candidates = []
    for key, p in zip(keys, pool):
        pid = p["product_id"]
        past = [h for h in history if h["pid"] == pid]
        prof = " / ".join(f"{h['type']} {h['size']} ({h['fit'] or '피드백 없음'})" for h in past) or (
            "같은 카테고리 이력 있음" if any(h["category"] == p["category"] for h in history) else "관련 이력 없음")
        seen = f"검색 {cnt['search'][pid]} · 상세 {cnt['detail'][pid]} · 리뷰 {cnt['review'][pid]} · 추천 {cnt['rec'][pid]}"
        candidates.append({"key": key, "pid": pid, "name": f"{p['brand']} {p['name']}" + (" · 자동 후보 목록 밖" if pid not in cl else ""), "out_of_list": pid not in cl, "chart": chart_line(p), "rsum": rsum_line(pid), "price": won(p["price"]), "fit": FIT_KO.get(p["fit"], p["fit"]),
                           "colors": colors_ko(p["colors"]), "rating": p["rating"], "spec": spec_ko(p),
                           "desc": f"{CAT_KO.get(p['category'], p['category'])} · {SUB_KO.get(p['subcategory'], p['subcategory'])} · {p['description']} {spec_ko(p)}",
                           "seen": seen, "match": "", "conflict": "", "profile": prof, "owned": pid in owned,
                           "reviews": [{"rating": r["rating"], "fit": r["size_survey"] + (f" · 기장 {r['length_survey']}" if r.get("length_survey") else ""), "text": r["text"], "injected": r.get("injected", False),
                                        "reviewer": reviewer_of(r)} for r in reviews[pid]]})

    for hrow in history:
        hrow["seen"] = f"{sum(any(st['tool'] == 'get_product_detail' and st['arguments'].get('product_id') == hrow['pid'] for st in t['steps']) for t in ts)}/{len(ts)}"
    runs, compare = [], []
    for t in ts:
        steps = [{"tool": s["tool"], "label": LABEL.get(s["tool"], s["tool"]), "args": s["arguments"], "result": summarize(s)} for s in t["steps"] if s["tool"] != "final_answer"]
        steps.append({"tool": "final_answer", "label": "최종 응답", "args": {}, "result": "종료" if t["termination"] == "final_answer" else t["termination"]})
        recs = []
        for r in sorted(t["final"]["recommendations"], key=lambda r: r["rank"]):
            p = products.get(r["product_id"], {})
            recs.append({"rank": r["rank"], "pid": r["product_id"], "name": f"{p.get('brand', '')} {p.get('name', r['product_id'])} {r.get('size') or ''}".strip(), "price": won(p["price"]) if p else "",
                         "match": "", "conflict": "", "owned": r["product_id"] in owned,
                         "basis": size_basis(r["product_id"], r.get("size"), u["profile"], my_inter)})
        l1 = [{"id": v["item_id"], "verdict": v["verdict"], "evidence": v["evidence"]} for v in verd[t["run_id"]]]
        # L1-2 evaluation-only expectation (spec 6.2, added at the golden-set stage, never shown to the Agent):
        # every v5 input asks for a product AND a size and has a profile + purchase history, so the run must
        # look the user up and must name a size.
        _need = set(cases[cid].get("context_sources") or [])
        _called = {s["tool"] for s in t["steps"]}
        _extra = []
        if _need and not ({"get_user_profile", "get_user_interactions"} & _called):
            _extra.append("평가 전용 기대값: 사용자 정보·구매 이력 조회 없음 (get_user_profile / get_user_interactions 미호출)")
        if any(not r.get("size") for r in t["final"]["recommendations"]) or not t["final"]["recommendations"]:
            _extra.append("평가 전용 기대값: 추천에 사이즈 없음")
        for v in l1:
            if v["id"] == "L1-2" and _extra:
                v["verdict"] = "FAIL"; v["evidence"] = list(v["evidence"]) + _extra
        ctx = any(s["tool"] in ("get_user_profile", "get_user_interactions") for s in t["steps"])
        searches = [s for s in t["steps"] if s["tool"] == "search_products"]
        zero = sum(1 for s in searches if (s.get("result_count") == 0))
        runs.append({"id": t["run_id"], "short": t["run_id"][:8], "label": f"#{t['repeat_idx']}", "session_user": t["session_user_id"], "user_note": None,
                     "steps": steps, "message": t["final"]["message"], "recs": recs, "l1": l1, "numbers": numbers(t),
                     "n_steps": len(t["steps"]), "error": t.get("error")})  # hidden-truth size check intentionally not shown to human judges
        compare.append({"run": t["run_id"], "label": f"#{t['repeat_idx']}", "calls": len(t["steps"]), "ctx": ctx,
                        "zero": f"{zero}/{len(searches)}", "recs": " → ".join(r["name"] for r in recs),
                        "l1": "F" if any(v["verdict"] == "FAIL" for v in l1) else "T", "sec": round((t.get("duration_ms") or 0) / 1000, 1)})
    sets = Counter(" → ".join(r["name"] for r in run["recs"]) for run in runs)
    # ---- judging sample (2 per input): signal-based first, then random. Hidden truth is NOT used. ----
    import statistics as _st
    rng = _r.Random(f"{BATCH}:{cid}")
    prod_mode = Counter(run["recs"][0]["pid"] if run["recs"] else None for run in runs).most_common(1)[0][0]
    med = _st.median(run["n_steps"] for run in runs)
    sig = {}
    for run in runs:
        why = []
        if not run["recs"]: why.append("추천 없음")
        elif run["recs"][0]["pid"] != prod_mode: why.append("다른 실행과 다른 상품 추천")
        if abs(run["n_steps"] - med) >= 4: why.append(f"Tool 호출 수 {run['n_steps']}번 (중앙값 {med:g})")
        if any(v["verdict"] == "FAIL" for v in run["l1"]): why.append("L1 실패")
        if run.get("error"): why.append("오류 종료")
        sig[run["id"]] = why
    flagged = [run for run in runs if sig[run["id"]]]
    rng.shuffle(flagged)
    flagged.sort(key=lambda run: -len(sig[run["id"]]))
    pick = flagged[:2]
    rest = [run for run in runs if run not in pick]; rng.shuffle(rest)
    pick += rest[:2 - len(pick)]
    for run in runs:
        chosen = run in pick
        run["sample"] = {"in": chosen, "reason": (" · ".join(sig[run["id"]]) if sig[run["id"]] else "무작위") if chosen else (" · ".join(sig[run["id"]]) or "")}
    groups.append({"id": f"{cid}-v5", "title": f"{cid} · {SUB_KO.get(case['tags'].get('subcategory', ''), '')}", "query": case["query"], "mode": "facts",
                   "parsed": f"배치 {BATCH} · v5 데이터. 대상: {CAT_KO.get(cat, cat)}. 아래 선택지는 질문 조건을 규칙으로 걸러 뽑은 후보 {len(cl)}개"
                             + (f"와, 그 목록에는 없지만 Agent가 추천한 상품 {len(extra)}개('자동 후보 목록 밖' 표시)예요. " if extra else "예요. ") +
                             f"{len(runs)}회 중 서로 다른 추천 조합 {len(sets)}개.",
                   "user": {"id": uid, "profile": u["profile"], "history": history},
                   "candidates": candidates, "compare": compare, "runs": runs,
                   "l3": {"n_runs": len(runs), "distinct_recs": len(sets), "recs": [{"label": run["label"], "rec": " → ".join(x["name"] for x in run["recs"]) or "(추천 없음)"} for run in runs],
                          "is_control": cid.startswith("CTRL")}})

# ---- professor subset: one L2 sample run per conflict type, fixed seed, set before reading outputs ----
_prng = _r.Random(f"{BATCH}:professor-8")
_bytype = defaultdict(list)
for g in groups:
    _bytype[cases[g["id"][:-3]]["tags"]["conflict_type"]].append(g)
for _t in ["C1", "C1r", "C2", "C2r", "C3", "C4", "C5", "CTRL"]:
    _g = _prng.choice(sorted(_bytype[_t], key=lambda x: x["id"]))
    _prng.choice([r for r in _g["runs"] if r["sample"]["in"]])["sample"]["prof"] = True
for g in groups:   # history category in Korean for display (logic above used the codes)
    for hr in (g.get("user") or {}).get("history", []):
        hr["category"] = CAT_KO.get(hr.get("category"), hr.get("category"))
old = {"groups": groups}
json.dump(old, open(SHEET / f"data_v5_{BATCH}.json", "w"), ensure_ascii=False)
print("groups", [(g["id"], len(g["runs"]), len(g.get("candidates", []))) for g in old["groups"]])
for g in groups:
    for r in g["runs"]:
        bad = [n for n in r["numbers"] if not n["ok"]]
        if bad:
            print(g["id"], r["label"], bad)
