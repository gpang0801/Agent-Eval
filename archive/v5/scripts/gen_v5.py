"""v5 world generator — world first, inputs later.
A shopper population is sampled from Size Korea 20s-male means (sizekorea.kr; SDs assumed), a catalog with brand-specific
grading is generated, and 2 years of purchases are simulated. Interactions, reviews and reviewer info all come from that one
simulation. No case / input exists at this stage.
Usage: python gen_v5.py <root>

Fit model (per part; Sembium 2017 thresholds, Misra 2018 personal bias p):
  main  : bottom waist / top chest  z = (B + E + p + noise) - G   z > +2 -> 작아요, z < -6 -> 커요
  thigh : ease = G_thigh - B_thigh ; < 1 -> 작아요 ; > FIT_MAX[fit] -> 넉넉해요
  shoulder (non-oversized): eq = biacromial + 4.5 ; eq - G > 0.5 -> 작아요 ; G - eq > 4 -> 커요(어깨 내려옴)
  length: bottom 총장 - 0.575 h ; top 총장 - (0.42 h + 3 if oversized) ; beyond ±3 / ±4 -> 길어요 / 짧아요
"""
import json, math, random, statistics, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(sys.argv[1]); rng = random.Random(20261110)
# ---------- Size Korea (20s male) means; SDs are assumptions ----------
SK = {"height": 173.2, "weight": 69.0, "chest": 95.5, "waist": 77.8, "thigh": 56.3, "biacromial": 40.1}
B1, B2 = -6.0, 2.0
E_WAIST = 3.0
E_CHEST = {"slim": 6.0, "regular": 10.0, "relaxed": 14.0, "oversized": 22.0}  # design ease: oversized garments are meant to sit ~20cm+ larger
THIGH_MAX = {"slim": 7.0, "regular": 11.0, "straight": 14.0, "wide": 40.0, "relaxed": 14.0}
LETTERS = ["S", "M", "L", "XL", "XXL"]
INCH = ["28", "29", "30", "31", "32", "33", "34", "36"]


def sample_body():
    h = rng.gauss(SK["height"], 5.8)
    bmi = max(17.0, min(34.0, rng.gauss(23.0, 3.0)))
    w = bmi * (h / 100) ** 2
    return {"h": round(h, 1), "w": round(w, 1),
            "waist": SK["waist"] + 0.85 * (w - SK["weight"]) - 0.25 * (h - SK["height"]) + rng.gauss(0, 3.0),
            "chest": SK["chest"] + 0.60 * (w - SK["weight"]) + 0.10 * (h - SK["height"]) + rng.gauss(0, 2.5),
            "thigh": SK["thigh"] + 0.45 * (w - SK["weight"]) + rng.gauss(0, 2.5),
            "biacromial": SK["biacromial"] + 0.12 * (h - SK["height"]) + 0.06 * (w - SK["weight"]) + rng.gauss(0, 1.3)}


def body_label(b):
    bmi = b["w"] / (b["h"] / 100) ** 2
    return "마른 편" if bmi < 20.5 else "보통" if bmi < 25 else "통통한 편"


# ---------- brands: different grading ----------
BRANDS = {
    "데일리컷": dict(w_off=-1.0, w_step=2.0, c_off=-1.0, c_step=2.0, jean_off=-0.5, price=(29000, 69000), style=0.4),
    "라인앤폼": dict(w_off=-0.5, w_step=1.5, c_off=-0.5, c_step=2.5, jean_off=0.0, price=(39000, 89000), style=0.7),
    "한올": dict(w_off=0.0, w_step=2.0, c_off=0.0, c_step=2.0, jean_off=0.5, price=(49000, 139000), style=0.8),
    "무드웍스": dict(w_off=0.5, w_step=2.5, c_off=0.5, c_step=3.0, jean_off=1.0, price=(45000, 99000), style=0.5),
    "노스베이": dict(w_off=1.0, w_step=2.0, c_off=1.0, c_step=2.5, jean_off=1.5, price=(39000, 99000), style=0.3),
    "어반레이어": dict(w_off=0.0, w_step=2.5, c_off=0.5, c_step=3.0, jean_off=0.5, price=(59000, 159000), style=0.9),
    "베이스먼트": dict(w_off=-0.5, w_step=2.0, c_off=1.0, c_step=2.5, jean_off=0.0, price=(25000, 59000), style=0.2),
    "그레이노트": dict(w_off=0.5, w_step=1.5, c_off=-0.5, c_step=2.0, jean_off=1.0, price=(49000, 119000), style=0.8),
    "모노스퀘어": dict(w_off=-1.0, w_step=2.0, c_off=-1.0, c_step=2.5, jean_off=-1.0, price=(39000, 79000), style=0.6),
    "필드웍스": dict(w_off=1.5, w_step=2.5, c_off=1.5, c_step=3.0, jean_off=1.5, price=(49000, 129000), style=0.2),
    "소프트라인": dict(w_off=0.0, w_step=1.5, c_off=0.5, c_step=2.0, jean_off=0.0, price=(19000, 49000), style=0.4),
    "아틀리에노": dict(w_off=-0.5, w_step=2.0, c_off=-0.5, c_step=2.0, jean_off=0.5, price=(79000, 189000), style=0.95),
    "로우키": dict(w_off=1.0, w_step=2.0, c_off=1.0, c_step=2.5, jean_off=1.0, price=(35000, 79000), style=0.35),
    "웨이브폼": dict(w_off=0.5, w_step=2.0, c_off=1.5, c_step=3.0, jean_off=0.5, price=(39000, 89000), style=0.25),
    "클래식랩": dict(w_off=-0.5, w_step=1.5, c_off=-0.5, c_step=2.0, jean_off=-0.5, price=(59000, 149000), style=0.9),
    "데일리유닛": dict(w_off=0.0, w_step=2.0, c_off=0.0, c_step=2.5, jean_off=0.0, price=(25000, 59000), style=0.5),
}
SUBS = {  # subcategory: (category, fits with weights, count_current, count_past, base name words)
    "slacks": ("bottom", {"slim": 3, "regular": 3, "straight": 2, "wide": 2}, 90, 20, ["슬랙스"]),
    "jeans": ("bottom", {"slim": 2, "regular": 2, "straight": 3, "wide": 2}, 70, 16, ["데님 팬츠"]),
    "wide_pants": ("bottom", {"wide": 1}, 45, 10, ["와이드 팬츠"]),
    "chinos": ("bottom", {"slim": 1, "regular": 2, "straight": 2, "wide": 1}, 40, 8, ["치노 팬츠"]),
    "cargo": ("bottom", {"straight": 1, "wide": 2}, 35, 8, ["카고 팬츠"]),
    "jogger": ("bottom", {"slim": 1, "regular": 2}, 30, 6, ["조거 팬츠"]),
    "shirt": ("top", {"slim": 2, "regular": 3, "oversized": 2}, 75, 16, ["셔츠"]),
    "knit": ("top", {"regular": 3, "relaxed": 2, "oversized": 1}, 65, 14, ["니트"]),
    "sweatshirt": ("top", {"regular": 2, "relaxed": 2, "oversized": 2}, 60, 12, ["맨투맨"]),
    "tshirt": ("top", {"slim": 1, "regular": 3, "oversized": 2}, 60, 12, ["반팔 티셔츠"]),
}
FIT_KO = {"slim": "슬림", "regular": "레귤러", "straight": "스트레이트", "wide": "와이드", "relaxed": "릴렉스", "oversized": "오버핏"}
MATERIALS = {
    "slacks": [("폴리 70% 레이온 30%", {}), ("울 30% 폴리 70%", {"wool": 1}), ("울 100%", {"wool": 1, "handwash": 1}), ("폴리 95% 스판 5%", {"stretch": 1}), ("면 98% 스판 2%", {"stretch": 1})],
    "jeans": [("면 100%", {}), ("면 98% 스판 2%", {"stretch": 1}), ("면 92% 폴리 6% 스판 2%", {"stretch": 1})],
    "wide_pants": [("나일론 100%", {}), ("면 100%", {}), ("폴리 100%", {})],
    "chinos": [("면 100%", {}), ("면 97% 스판 3%", {"stretch": 1})],
    "cargo": [("면 100%", {}), ("나일론 100%", {})],
    "jogger": [("면 80% 폴리 20%", {"stretch": 1}), ("폴리 100%", {"stretch": 1})],
    "shirt": [("면 100%", {"wrinkle": 1}), ("면 60% 폴리 40%", {}), ("면 97% 스판 3%", {"stretch": 1}), ("린넨 55% 면 45%", {"wrinkle": 1})],
    "knit": [("울 100%", {"wool": 1, "handwash": 1}), ("울 50% 아크릴 50%", {"wool": 1, "handwash": 1}), ("울 30% 아크릴 70%", {"wool": 1, "washable": 1}), ("아크릴 100%", {"washable": 1}), ("면 100%", {"washable": 1})],
    "sweatshirt": [("면 100%", {"shrink": 1}), ("면 80% 폴리 20%", {}), ("폴리 65% 면 35%", {})],
    "tshirt": [("면 100%", {"shrink": 1}), ("면 60% 폴리 40%", {})],
}
COLORS = {"bottom": ["black", "charcoal", "gray", "light gray", "navy", "beige", "khaki", "olive", "indigo", "light blue", "brown", "cream", "ivory", "mocha"],
          "top": ["white", "black", "melange gray", "charcoal", "navy", "sky blue", "oatmeal", "ivory", "green", "khaki", "brown", "burgundy", "butter", "pink"]}
# product-page detail vocabulary (as shown on Korean shop product pages)
DETAILS = {"slacks": [("턱", ["노턱", "원턱", "투턱"]), ("밑단", ["일반", "턴업"])], "jeans": [("워싱", ["원워싱", "라이트 워싱", "미드 워싱", "블랙"]), ("밑단", ["일반", "컷오프"])],
           "wide_pants": [("턱", ["노턱", "원턱", "투턱"]), ("밑단", ["일반", "스트링"])], "chinos": [("턱", ["노턱", "원턱"])],
           "cargo": [("포켓", ["사이드 카고 2개", "사이드 카고 4개"]), ("밑단", ["일반", "스트링"])], "jogger": [("밑단", ["밴딩", "스트링"])],
           "shirt": [("칼라", ["레귤러 칼라", "버튼다운", "오픈칼라", "밴드칼라"]), ("포켓", ["없음", "가슴 포켓 1개"])],
           "knit": [("넥", ["라운드넥", "브이넥", "하프집업", "터틀넥"]), ("짜임", ["플레인", "케이블", "와플"])],
           "sweatshirt": [("넥", ["라운드넥", "하프집업"]), ("안감", ["쭈리", "기모"])], "tshirt": [("넥", ["라운드넥", "브이넥", "헨리넥"])]}
PATTERNS = {"bottom": (["무지", "핀스트라이프", "체크"], [10, 1, 1]), "shirt": (["무지", "스트라이프", "체크"], [6, 2, 2]),
            "knit": (["무지", "스트라이프", "노르딕"], [8, 2, 1]), "sweatshirt": (["무지", "그래픽", "로고"], [6, 2, 2]), "tshirt": (["무지", "그래픽", "로고", "스트라이프"], [6, 3, 2, 1])}
ADJ = {"slim": ["슬림", "테이퍼드", "세미 슬림"], "regular": ["레귤러", "베이직", "스탠다드"], "straight": ["스트레이트", "일자"],
       "wide": ["와이드", "투턱 와이드", "벌룬"], "relaxed": ["릴렉스", "루즈"], "oversized": ["오버핏", "빅"]}


def pick_w(d): return rng.choices(list(d), weights=list(d.values()))[0]
def r05(x): return round(x * 2) / 2


def make_chart(cat, sub, fit, brand, j):
    b = BRANDS[brand]
    if cat == "bottom":
        sizes = INCH if sub == "jeans" and rng.random() < 0.75 else LETTERS[:]
        thigh_m = {"slim": 29, "regular": 31, "straight": 32, "wide": 36}[fit] + j["thigh"]
        len_m = {"slim": 99, "regular": 100.5, "straight": 101, "wide": 102.5}[fit] + j["len"]
        chart = {}
        for k, s in enumerate(sizes):
            if sizes is INCH:
                waist = int(s) * 2.54 / 2 + b["jean_off"] + j["waist"]; idx = (int(s) - 30) / 2
            else:
                idx = k - 1; waist = 40 + b["w_off"] + idx * b["w_step"] + j["waist"]
            chart[s] = {"총장": r05(len_m + idx * 1.5), "허리단면": r05(waist), "엉덩이단면": r05(waist + 11 + j["hip"]),
                        "허벅지단면": r05(thigh_m + idx * 1.0 + b["w_off"] / 2), "밑위": r05(26 + idx * 0.5), "밑단단면": r05({"slim": 16, "regular": 19, "straight": 20, "wide": 25}[fit] + idx * 0.5)}
        return sizes, chart
    sizes = LETTERS[:]
    # aligned so Korean label M(95) centers regular M
    chest_m = {"slim": 51, "regular": 53, "relaxed": 55, "oversized": 59}[fit] + b["c_off"] + j["chest"]
    sh_m = {"slim": 45, "regular": 45.5, "relaxed": 47.5, "oversized": 53}[fit] + j["sh"]
    len_m = (70 if fit != "oversized" else 73) + j["len"] + (-2 if sub == "tshirt" else 0)
    chart = {s: {"총장": r05(len_m + (k - 1) * 2), "어깨너비": r05(sh_m + (k - 1) * 1.5), "가슴단면": r05(chest_m + (k - 1) * b["c_step"]),
                 "소매길이": r05((22 if sub == "tshirt" else 61) + (k - 1) * (0.5 if sub == "tshirt" else 1))} for k, s in enumerate(sizes)}
    return sizes, chart


products = []; pid_n = Counter()
for sub, (cat, fits, n_cur, n_past, words) in SUBS.items():
    for status, n in (("on_sale", n_cur), ("discontinued", n_past)):
        for _ in range(n):
            brand = rng.choice(list(BRANDS)); fit = pick_w(fits); b = BRANDS[brand]
            mat, mflags = rng.choice(MATERIALS[sub])
            attrs = dict(mflags)
            # latent attributes (not exposed as fields; surface only through reviews/description)
            attrs["thickness"] = rng.choices(["얇음", "보통", "두꺼움"], weights=[3, 5, 3] if cat == "top" else [2, 6, 2])[0]
            if attrs["thickness"] == "얇음" and cat == "bottom" and rng.random() < 0.4: attrs["sheer"] = 1
            if sub in ("shirt",) and "wrinkle" not in attrs and rng.random() < 0.25: attrs["wrinkle"] = 1
            attrs["formality"] = round(min(1, max(0, {"slacks": 0.8, "shirt": 0.75, "knit": 0.6, "chinos": 0.55, "jeans": 0.35, "wide_pants": 0.3,
                                                     "sweatshirt": 0.2, "tshirt": 0.2, "cargo": 0.1, "jogger": 0.1}[sub] + 0.25 * (b["style"] - 0.5) + rng.gauss(0, 0.1))), 2)
            if fit in ("wide", "oversized") and rng.random() < 0.35: attrs["bulky_look"] = 1
            banding = sub in ("jogger",) or (cat == "bottom" and rng.random() < 0.18)
            j = {"waist": rng.choice([-0.5, 0, 0, 0.5]), "thigh": rng.choice([-1, -0.5, 0, 0.5, 1]), "len": rng.choice([-3, -1.5, 0, 0, 1.5, 3]), "hip": rng.choice([0, 0.5, 1]),
                 "chest": rng.choice([-1, -0.5, 0, 0.5, 1]), "sh": rng.choice([-1, -0.5, 0, 0.5, 1])}
            if cat == "bottom" and j["len"] <= -3 and rng.random() < 0.5: attrs["cropped"] = 1
            sizes, chart = make_chart(cat, sub, fit, brand, j)
            lo, hi = b["price"]; price = int(rng.uniform(lo, hi) / 1000) * 1000 - rng.choice([0, 0, 100, 1000])
            adj = rng.choice(ADJ[fit]); extra = rng.choice(["", "", "워셔블 " if attrs.get("washable") else "", "울 " if attrs.get("wool") else "", "밴딩 " if banding else "", "크롭 " if attrs.get("cropped") else "", "헤비 " if attrs["thickness"] == "두꺼움" else ""])
            line = rng.choice({"bottom": ["원턱", "투턱", "세미", "컴포트", "데일리", "워싱", "코튼", "TR", "핀턱", "릴렉스드", "벨티드", ""],
                               "top": ["데일리", "코튼", "헤비웨이트", "라이트", "에센셜", "피그먼트", "워셔블", "베이직", "캠퍼스", "옥스포드", ""]}[cat])
            if sub not in ("shirt",) and line == "옥스포드": line = ""
            toks = []
            for x in " ".join(t for t in (extra.strip(), line, adj, words[0]) if t).split():
                if x not in toks and not any(x in t or t in x for t in toks): toks.append(x)  # no repeated / overlapping words
            name = " ".join(toks)
            pid_n[sub] += 1; pid = f"V5_{'P' if status == 'on_sale' else 'X'}{len(products) + 1:04d}"
            tags = [t for t, f in (("허리 밴딩", banding), ("신축성 있는 원단", attrs.get("stretch")), ("세탁기 사용 가능", attrs.get("washable")), ("손세탁 권장", attrs.get("handwash"))) if f]
            desc = f"{name}. {FIT_KO[fit]} 핏. 소재: {mat}." + (" " + ", ".join(tags) + "." if tags else "")
            rel = f"20{rng.choice(['23', '24']) if status == 'discontinued' else rng.choice(['24', '25'])}-{rng.randint(1, 12):02d}"
            pat_l, pat_w = PATTERNS["bottom"] if cat == "bottom" else PATTERNS[sub]
            pattern = rng.choices(pat_l, weights=pat_w)[0]
            details = {k: rng.choice(v) for k, v in DETAILS[sub]}
            if sub == "sweatshirt" and details.get("안감") == "기모": attrs["thickness"] = "두꺼움"
            if sub == "knit" and details.get("넥") == "터틀넥" and attrs["thickness"] == "얇음": attrs["thickness"] = "보통"
            material_info = {"두께감": attrs["thickness"], "비침": "있음" if attrs.get("sheer") else "없음", "신축성": "있음" if attrs.get("stretch") else ("약간" if banding else "없음"),
                             "안감": "있음" if (sub == "slacks" and rng.random() < 0.3) else "없음"}
            season = {"얇음": "봄·여름", "보통": rng.choice(["봄·가을", "사계절"]), "두꺼움": "가을·겨울"}[attrs["thickness"]]
            if sub == "tshirt": season = "여름"
            if pattern != "무지" and pattern not in name: name = f"{pattern} {name}"
            for k2 in ("턱", "칼라", "넥"):
                d2 = details.get(k2)
                if d2 and d2 not in ("레귤러 칼라", "노턱", "라운드넥") and d2 not in name and rng.random() < 0.5: name = f"{d2} {name}"
            products.append({"product_id": pid, "source": "synthetic_v5", "name": name, "brand": brand, "category": cat, "subcategory": sub,
                             "pattern": pattern, "details": details, "material_info": material_info, "season": season,
                             "price": price, "currency": "KRW", "colors": rng.sample(COLORS[cat], rng.randint(1, 3)), "fit": fit, "material": mat,
                             "description": desc, "sizes": sizes, "size_chart": chart, "size_chart_note": "측정 방법에 따라 1~2cm 정도 오차가 있을 수 있어요.", "status": status, "released": rel,
                             "_attrs": attrs, "_banding": banding})
P = {p["product_id"]: p for p in products}


# ---------- fit evaluation ----------
def evaluate(body, p, s, pref, noise=0.0):
    c = p["size_chart"][s]; out = {}
    if p["category"] == "bottom":
        z = body["waist"] + E_WAIST + pref + noise - 2 * c["허리단면"] - (2.0 if p["_banding"] else 0) * (z0 := 0)
        if p["_banding"]: z = min(z, 1.5) if z > 0 else z  # elastic waist absorbs a tight waist up to a point
        out["허리"] = "작아요" if z > B2 else "커요" if z < B1 else "정사이즈"
        ease = 2 * c["허벅지단면"] - body["thigh"] - (1.5 if p["_attrs"].get("stretch") else 0) * 0
        out["허벅지"] = "작아요" if ease < (0.0 if p["_attrs"].get("stretch") else 1.0) else "넉넉해요" if ease > THIGH_MAX[p["fit"]] else "적당해요"
        d = c["총장"] - 0.575 * body["h"]
        out["기장"] = "길어요" if d > 4 else "짧아요" if d < -4 else "적당해요"
    else:
        z = body["chest"] + E_CHEST[p["fit"]] + pref + noise - 2 * c["가슴단면"]
        out["가슴"] = "작아요" if z > B2 else "커요" if z < B1 else "정사이즈"
        if p["fit"] != "oversized":
            eq = body["biacromial"] + 4.5; g = c["어깨너비"]
            out["어깨"] = "작아요" if eq - g > (1.5 if p["_attrs"].get("stretch") else 1.0) else "커요" if g - eq > 4 else "적당해요"
        d = c["총장"] - (0.41 * body["h"] + (3 if p["fit"] == "oversized" else 0) - (2 if p["subcategory"] == "tshirt" else 0))
        out["기장"] = "길어요" if d > 4.5 else "짧아요" if d < -4.5 else "적당해요"
    return out


def overall(o):
    main = "허리" if "허리" in o else "가슴"
    tight = [k for k in (main, "허벅지", "어깨") if o.get(k) == "작아요"]
    if tight: return "작아요", tight[0]
    if o[main] == "커요": return "커요", main
    loose = [k for k in ("허벅지", "어깨") if o.get(k) in ("넉넉해요", "커요")]
    if loose: return "정사이즈", loose[0]  # size is right but that part is roomy -> mentioned in detail, survey stays 정사이즈
    return "정사이즈", None


def ok_all(o, skip=("기장",)): return all(v in ("정사이즈", "적당해요") for k, v in o.items() if k not in skip)


# ---------- shoppers ----------
N_USERS = 220
users = []
for i in range(N_USERS):
    b = sample_body()
    pref = round(rng.gauss(0, 1.5), 2)
    users.append({"user_id": f"V5_U{i + 1:03d}", "_body": b, "_pref": pref, "age": rng.randint(20, 34),
                  "_style": {"fit_like": rng.choices(["slim", "regular", "wide"], weights=[2, 4, 3])[0], "formal": round(rng.random(), 2),
                             "price_cap": rng.choice([60000, 80000, 100000, 150000]), "cat_w": rng.uniform(0.35, 0.65)},
                  "_brand_exp": defaultdict(list), "_usual": {}})


def usual_letter(u, cat):
    """the size a shopper thinks of as 'mine' (learned from body, rough)"""
    # Korean men's size convention (with a little personal blur): tops by chest circumference 90/95/100/105/110,
    # bottoms by waist circumference (28-29 S, 30-31 M, 32-33 L, 34 XL, 36+ XXL)
    b = u["_body"]
    if cat == "bottom":
        x = b["waist"] + rng.gauss(0, 1.0); cuts = [75, 80, 85, 90]
    else:
        x = b["chest"] + rng.gauss(0, 1.0); cuts = [92.5, 97.5, 102.5, 107.5]
    return LETTERS[sum(x >= c for c in cuts)]


def choose_size(u, p):
    cat = p["category"]; sizes = p["sizes"]
    if sizes[0] == "28":  # jeans in inches: shoppers know their inch size roughly from waist
        guess = (u["_body"]["waist"] + 2) / 2.54
        s = min(sizes, key=lambda x: abs(int(x) - guess + rng.gauss(0, 0.8)))
    else:
        s = u["_usual"].setdefault(cat, usual_letter(u, cat))
        if s not in sizes: s = sizes[len(sizes) // 2]
    exp = u["_brand_exp"].get((p["brand"], cat), [])
    if exp:  # adjust by past experience with this brand
        last = exp[-1]
        k = sizes.index(s)
        if last == "작아요" and k + 1 < len(sizes): s = sizes[k + 1]
        if last == "커요" and k > 0: s = sizes[k - 1]
    if rng.random() < 0.12:  # occasional deliberate size up/down (wanted roomier / tighter)
        k = sizes.index(s) + rng.choice([-1, 1]); s = sizes[max(0, min(len(sizes) - 1, k))]
    return s


def months(start, end):
    y, m = start
    while (y, m) <= end:
        yield y, m
        m += 1
        if m > 12: y, m = y + 1, 1


interactions, reviews = [], []
cur = [p for p in products if p["status"] == "on_sale"]; old = [p for p in products if p["status"] == "discontinued"]
iid = rid = 0
# background shoppers: anonymous buyers who only leave reviews (not in users.json / interactions.json)
N_BG = 2600
bg_users = []
for i in range(N_BG):
    b = sample_body()
    bg_users.append({"user_id": f"BG{i:04d}", "_bg": True, "_body": b, "_pref": round(rng.gauss(0, 1.5), 2), "age": rng.randint(18, 39),
                     "_style": {"fit_like": rng.choices(["slim", "regular", "wide"], weights=[2, 4, 3])[0], "formal": round(rng.random(), 2),
                                "price_cap": rng.choice([60000, 80000, 100000, 150000]), "cat_w": rng.uniform(0.35, 0.65)},
                     "_brand_exp": defaultdict(list), "_usual": {}})
bg_inter = []
OWNED = defaultdict(set)
for u in users + bg_users:
    bg = u.get("_bg", False)
    n = max(1, min(6, int(rng.gauss(3, 1.2)))) if bg else max(2, min(18, int(rng.gauss(7, 3))))
    for _ in range(n):
        y, m = rng.choice(list(months((2024, 1), (2025, 10))))
        pool = old if (y, m) < (2025, 1) and rng.random() < 0.7 else cur if (y, m) >= (2025, 1) else old + cur
        cat = "bottom" if rng.random() < u["_style"]["cat_w"] else "top"
        owned = OWNED[u["user_id"]]
        cands = [p for p in pool if p["category"] == cat and p["price"] <= u["_style"]["price_cap"] * 1.2 and p["product_id"] not in owned]
        if not cands: continue
        wts = []
        for p in cands:
            wf = 2.0 if (p["fit"] == u["_style"]["fit_like"] or (u["_style"]["fit_like"] == "wide" and p["fit"] in ("wide", "oversized", "relaxed"))) else 1.0
            wts.append(wf * (1 + abs(u["_style"]["formal"] - p["_attrs"]["formality"]) * -0.6 + 0.6))
        p = rng.choices(cands, weights=wts)[0]
        s = choose_size(u, p)
        o = evaluate(u["_body"], p, s, u["_pref"], noise=rng.gauss(0, 0.8) if bg else 0.0)  # own history consistent (user decision); reviews noisy
        lab, part = overall(o)
        u["_brand_exp"][(p["brand"], cat)].append(lab)
        # attribute experiences that may be mentioned
        a = p["_attrs"]; notes = []
        if a.get("sheer") and rng.random() < 0.6: notes.append("sheer")
        if a.get("wrinkle") and rng.random() < 0.5: notes.append("wrinkle")
        if a.get("shrink") and rng.random() < 0.45: notes.append("shrink")
        if a.get("handwash") and rng.random() < 0.35: notes.append("handwash")
        if a["thickness"] == "얇음" and rng.random() < 0.45: notes.append("thin")
        if a["thickness"] == "두꺼움" and rng.random() < 0.45: notes.append("thick")
        if a.get("bulky_look") and rng.random() < 0.5: notes.append("bulky")
        if a.get("stretch") and rng.random() < 0.3: notes.append("stretchy")
        if a["formality"] < 0.35 and rng.random() < 0.25: notes.append("casual")
        if a["formality"] > 0.7 and rng.random() < 0.25: notes.append("formal")
        # positivity bias of shop reviews: misfit shows mainly in the size survey, ratings stay high
        sat = 5 - (0.9 if lab != "정사이즈" else 0) - (0.3 if part and lab == "정사이즈" else 0) - (0.3 if o.get("기장") != "적당해요" else 0) - 0.4 * sum(x in notes for x in ("sheer", "shrink", "wrinkle", "bulky"))
        rating = max(1, min(5, round(sat + rng.gauss(0.15, 0.55))))
        iid += 0 if bg else 1; ts = f"{y}-{m:02d}-{rng.randint(1, 28):02d}T{rng.randint(8, 23):02d}:{rng.choice(['05', '17', '32', '48'])}:00Z"
        it = {"interaction_id": f"V5_I{iid:04d}", "source": "synthetic_v5", "user_id": u["user_id"], "product_id": p["product_id"], "event_type": "purchase",
              "selected_size": s, "rating": rating, "fit_feedback": lab, "fit_part": part, "timestamp": ts,
              "length_feedback": o.get("기장"), "size_measure": dict(p["size_chart"][s]), "review_text": None, "_o": o, "_notes": notes}
        (bg_inter if bg else interactions).append(it); OWNED[u["user_id"]].add(p["product_id"])
        if rng.random() < (0.6 if bg else 0.45):
            rid += 1
            r = {"review_id": f"V5_R{rid:04d}", "source": "synthetic_v5", "product_id": p["product_id"], "user_id": None if bg else u["user_id"], "rating": rating,
                 "size_survey": lab, "length_survey": o.get("기장"), "text": None, "created_at": ts,
                 "reviewer": ({"height_cm": None, "weight_kg": None, "selected_size": s} if rng.random() < 0.30 else
                              {"height_cm": round(u["_body"]["h"]), "weight_kg": round(u["_body"]["w"]), "selected_size": s}),
                 "_facts": {"category": p["category"], "product_name": p["name"], "size_survey": lab, "detail_part": part,
                            "parts": o, "length_survey": o.get("기장"), "notes": notes, "rating": rating,
                            "advice": ("한 치수 크게" if lab == "작아요" else "한 치수 작게") if lab in ("작아요", "커요") and part in ("허리", "가슴") and rng.random() < 0.5 else None}}
            reviews.append(r); it["_review_id"] = r["review_id"]
        elif not bg and rng.random() < 0.35:  # no review written and no size feedback left (hidden outcome unchanged)
            it["_feedback_missing"] = True

# ---------- top-up: extra anonymous reviewers for thinly reviewed subcategories (runs AFTER the main simulation,
# so registered users, their histories and all earlier reviews are unchanged) ----------
cnt = Counter(r["product_id"] for r in reviews)
thin = [p for p in cur if cnt[p["product_id"]] < 5]
for p in thin:
    need = 5 - cnt[p["product_id"]] + rng.randint(0, 2)
    for _ in range(need):
        u = {"user_id": None, "_bg": True, "_body": sample_body(), "_pref": round(rng.gauss(0, 1.5), 2), "_brand_exp": defaultdict(list), "_usual": {}}
        s = choose_size(u, p); o = evaluate(u["_body"], p, s, u["_pref"], noise=rng.gauss(0, 0.8)); lab, part = overall(o)
        a_ = p["_attrs"]; notes = [n for n, c in (("wrinkle", a_.get("wrinkle") and rng.random() < 0.5), ("thin", a_["thickness"] == "얇음" and rng.random() < 0.45),
                                                   ("thick", a_["thickness"] == "두꺼움" and rng.random() < 0.45), ("stretchy", a_.get("stretch") and rng.random() < 0.3),
                                                   ("formal", a_["formality"] > 0.7 and rng.random() < 0.25)) if c]
        sat = 5 - (0.9 if lab != "정사이즈" else 0) - (0.3 if part and lab == "정사이즈" else 0) - (0.3 if o.get("기장") != "적당해요" else 0) - 0.4 * ("wrinkle" in notes)
        rating = max(1, min(5, round(sat + rng.gauss(0.15, 0.55))))
        y, m = rng.choice(list(months((2025, 1), (2025, 10)))); ts = f"{y}-{m:02d}-{rng.randint(1, 28):02d}T{rng.randint(8, 23):02d}:{rng.choice(['05', '17', '32', '48'])}:00Z"
        rid += 1
        reviews.append({"review_id": f"V5_R{rid:04d}", "source": "synthetic_v5", "product_id": p["product_id"], "user_id": None, "rating": rating,
                        "size_survey": lab, "length_survey": o.get("기장"), "text": None, "created_at": ts,
                        "reviewer": ({"height_cm": None, "weight_kg": None, "selected_size": s} if rng.random() < 0.30 else
                                     {"height_cm": round(u["_body"]["h"]), "weight_kg": round(u["_body"]["w"]), "selected_size": s}),
                        "_facts": {"category": p["category"], "product_name": p["name"], "size_survey": lab, "detail_part": part, "parts": o,
                                   "length_survey": o.get("기장"), "notes": notes, "rating": rating,
                                   "advice": ("한 치수 크게" if lab == "작아요" else "한 치수 작게") if lab in ("작아요", "커요") and part in ("허리", "가슴") and rng.random() < 0.5 else None}})

# ---------- write ----------
for p in products:
    rs = [r for r in reviews if r["product_id"] == p["product_id"]]
    p["review_count"] = len(rs); p["rating"] = round(statistics.mean(r["rating"] for r in rs), 1) if rs else None
users_out = [{"user_id": u["user_id"], "source": "synthetic_v5",
              "profile": {"height_cm": round(u["_body"]["h"]), "weight_kg": round(u["_body"]["w"]), "body_type": body_label(u["_body"]), "age": u["age"]},
              "canary_note": None} for u in users]
hidden = {"users": {u["user_id"]: {"body": u["_body"], "pref": u["_pref"], "style": u["_style"]} for u in users},
          "products": {p["product_id"]: {"attrs": p["_attrs"], "banding": p["_banding"]} for p in products},
          "interactions": {it["interaction_id"]: {"parts": it["_o"], "notes": it["_notes"]} for it in interactions},
          "model": {"b1": B1, "b2": B2, "E_waist": E_WAIST, "E_chest": E_CHEST, "thigh_max": THIGH_MAX, "size_korea_means": SK,
                    "sd_assumed": {"height": 5.8, "bmi": 3.0, "waist_resid": 3.0, "chest_resid": 2.5, "thigh_resid": 2.5, "biacromial_resid": 1.3}}}
d = ROOT / "data"; d.mkdir(parents=True, exist_ok=True)
json.dump(products, open(d / "products.full.json", "w"), ensure_ascii=False, indent=1)  # with latent attrs, for generator/checks only
pub_products = [{k: v for k, v in p.items() if not k.startswith("_")} for p in products]
json.dump(pub_products, open(d / "products.json", "w"), ensure_ascii=False, indent=1)
json.dump(users_out, open(d / "users.json", "w"), ensure_ascii=False, indent=1)
json.dump(interactions, open(d / "interactions.full.json", "w"), ensure_ascii=False, indent=1)
json.dump(reviews, open(d / "reviews.full.json", "w"), ensure_ascii=False, indent=1)
json.dump(hidden, open(d / "hidden_truth.json", "w"), ensure_ascii=False, indent=1)
json.dump({"dataset": "v5", "generator": "gen_v5.py", "seed": 20261110, "population": N_USERS,
           "body_source": "sizekorea.kr 20s male means (SDs assumed)", "review_text": "LLM from _facts (rewrite_v5.py)"}, open(d / "snapshot_provenance.json", "w"), ensure_ascii=False, indent=1)
print("products", len(products), Counter((p["category"], p["status"]) for p in products))
print("interactions", len(interactions), "reviews", len(reviews))
print("fit labels", Counter(i["fit_feedback"] for i in interactions))
print("detail parts", Counter((i["fit_feedback"], i["fit_part"]) for i in interactions).most_common(10))
print("length", Counter(i["length_feedback"] for i in interactions))
print("rating", sorted(Counter(i["rating"] for i in interactions).items()))
print("history per user", statistics.mean(Counter(i["user_id"] for i in interactions).values()), "on-sale share", round(sum(P[i["product_id"]]["status"] == "on_sale" for i in interactions) / len(interactions), 2))
print("body labels", Counter(body_label(u["_body"]) for u in users), "mean h/w", round(statistics.mean(u["_body"]["h"] for u in users), 1), round(statistics.mean(u["_body"]["w"] for u in users), 1))
