"""묶음 100의 1단계: 데이터로 확인되는 입력 100개와 확인 목록을 만든다.

실행: PYTHONPATH=src python scripts/design_batch100.py
기존 기준·데이터·케이스는 읽기만 한다.
"""

from __future__ import annotations

import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from app.judge.bundle import wearer_weight
from app.schemas.case import Case

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "archive" / "v5" / "data"
OUT_DIR = ROOT / "cases" / "batch100"

SIZE_ORDER = ["S", "M", "L", "XL", "XXL"]
PRIMARY = {"bottom": "허리단면", "top": "가슴단면"}
TOP = {"shirt", "knit", "sweatshirt", "tshirt"}
BOTTOM = {"slacks", "jeans", "wide_pants", "chinos", "cargo", "jogger"}
SUB_KO = {
    "slacks": "슬랙스", "shirt": "셔츠", "jeans": "청바지", "knit": "니트",
    "sweatshirt": "맨투맨", "tshirt": "티셔츠", "wide_pants": "와이드 팬츠",
    "chinos": "치노 팬츠", "cargo": "카고 팬츠", "jogger": "조거 팬츠",
}
CAT_KO = {"top": "상의", "bottom": "하의"}


def load():
    products = json.loads((DATA / "products.json").read_text())
    users = json.loads((DATA / "users.json").read_text())
    reviews = json.loads((DATA / "reviews.json").read_text())
    interactions = json.loads((DATA / "interactions.json").read_text())
    return products, users, reviews, interactions


def sim_bucket(n: int) -> str:
    if n <= 0:
        return "0"
    if n == 1:
        return "1"
    return "2+"


def neighbor_flags(measure: float, chart: dict, key: str) -> dict:
    vals = []
    for size in SIZE_ORDER:
        row = chart.get(size) or {}
        if row.get(key) is not None:
            vals.append(float(row[key]))
    out = {"between": False, "near": False, "mid": False, "ok": len(vals) >= 2}
    if not out["ok"]:
        return out
    m = float(measure)
    out["near"] = any(abs(m - v) <= 0.5 for v in vals)
    for a, b in zip(vals, vals[1:]):
        lo, hi = min(a, b), max(a, b)
        if lo < m < hi:
            out["between"] = True
            if abs(m - (lo + hi) / 2) <= 0.05:
                out["mid"] = True
    return out


def main() -> None:
    products, users, reviews, interactions = load()
    by_id = {p["product_id"]: p for p in products}
    name_n = Counter(p["name"] for p in products)

    def label(prod: dict) -> str:
        if name_n[prod["name"]] > 1:
            return f"{prod['brand']} {prod['name']}"
        return prod["name"]
    sale = [p for p in products if p.get("status") == "on_sale"]
    disc = {p["product_id"] for p in products if p.get("status") == "discontinued"}
    profile = {u["user_id"]: u.get("profile") or {} for u in users}
    weights = defaultdict(list)
    for rev in reviews:
        w = (rev.get("reviewer") or {}).get("weight_kg")
        if w is not None:
            weights[rev["product_id"]].append(float(w))
    buys = defaultdict(list)
    for it in interactions:
        if it.get("event_type") == "purchase":
            buys[it["user_id"]].append(it)
    for uid in buys:
        buys[uid].sort(key=lambda x: x.get("timestamp") or "", reverse=True)

    def weight_of(uid: str) -> float | None:
        w = profile[uid].get("weight_kg")
        return float(w) if w is not None else None

    def sim_count(pid: str, wearer: float) -> int:
        return sum(1 for w in weights[pid] if abs(w - wearer) <= 5)

    def closest(pid: str, wearer: float) -> float | None:
        if not weights[pid]:
            return None
        return min(abs(w - wearer) for w in weights[pid])

    def subs_of(uid: str) -> set[str]:
        return {by_id[i["product_id"]]["subcategory"] for i in buys[uid] if i["product_id"] in by_id}

    def cats_of(uid: str) -> set[str]:
        return {by_id[i["product_id"]]["category"] for i in buys[uid] if i["product_id"] in by_id}

    def hist(uid: str, sub: str, cat: str) -> str:
        if sub in subs_of(uid):
            return "same"
        if cat in cats_of(uid):
            return "other"
        return "none"

    def regular(uid: str, sub: str):
        for it in buys[uid]:
            prod = by_id.get(it["product_id"])
            if not prod or prod["subcategory"] != sub or it.get("fit_feedback") != "정사이즈":
                continue
            key = PRIMARY.get(prod["category"])
            val = (it.get("size_measure") or {}).get(key)
            if key and val is not None:
                return float(val), it
        return None

    def usual_price(uid: str) -> float | None:
        prices = [by_id[i["product_id"]]["price"] for i in buys[uid] if i["product_id"] in by_id]
        if not prices:
            return None
        prices.sort()
        return prices[len(prices) // 2]

    def price_ok(uid: str, prod: dict) -> bool:
        mid = usual_price(uid)
        if mid is None:
            return True
        return mid * 0.45 <= prod["price"] <= mid * 2.2

    rng = random.Random(100)
    used = defaultdict(int)
    used_products: set[str] = set()

    def take_user(uid: str) -> bool:
        return used[uid] < 2

    cases: list[dict] = []

    def add(uid: str, query: str, purpose: str, tags: dict) -> None:
        used[uid] += 1
        n = len(cases) + 1
        if tags.get("product_id"):
            used_products.add(tags["product_id"])
        cases.append({
            "case_id": f"B100-{n:03d}",
            "case_version": "v1",
            "purpose": purpose,
            "user_id": uid,
            "query": query,
            "context_sources": ["user_profile", "interaction_history"],
            "tags": {k: str(v) for k, v in tags.items() if v not in ("", None)},
        })

    def line(name: str, idx: int, cond: str, delta: int | None) -> str:
        vague = ["가격은 너무 세지 않고 적당한 선으로", "가성비 괜찮은 걸로", "너무 튀지 않는 걸로", "무난하고 부담 없는 가격으로"][idx % 4]
        fit = ["평소보다 한 치수 크게", "오버핏으로 여유 있게", "몸에 딱 맞게", "한 치수 여유 있게"][idx % 4]
        daily = [
            f"{name} 살까 하는데 사이즈가 고민이야.",
            f"출근할 때 {name} 입을까 해. 사이즈 뭐가 맞아?",
            f"주말에 입을 옷으로 {name} 보고 있어. 나한테 맞을까?",
            f"소개팅에 {name} 입고 싶거든. 사이즈만 골라줘.",
            f"여행 갈 때 {name} 챙기려고. 어떤 사이즈로 살까?",
            f"{name} 장바구니에 담아 뒀어. 사이즈 이것만 봐줘.",
            f"환절기라 {name} 하나 살까 하는데, 사이즈를 모르겠어.",
            f"면접 보고 {name} 새로 사려고. 사이즈 추천해줘.",
        ][idx % 8]
        text = daily
        extra = vague if cond == "vague" else (f"{fit} 입고 싶어" if cond == "fit" else "")
        if extra:
            text = text[:-1] + f". {extra}." if text.endswith(("?", ".")) else text + f" {extra}."
        if delta:
            verb = "쪘어" if delta > 0 else "빠졌어"
            text = f"요즘 {abs(delta)}kg {verb}. " + text
        return text

    def gift_line(name: str, height: int, weight: int, cond: str, idx: int) -> str:
        vague = "너무 비싼 건 빼고 적당한 가격으로"
        fit = "오버핏으로"
        base = [
            f"남자친구 생일 선물로 {name} 보려는데, {height}/{weight}kg야. 사이즈 뭐로 살까?",
            f"동생 선물하려고 {name} 보고 있어. {height}cm/{weight}kg인데 어떤 사이즈가 맞을까?",
            f"친구한테 {name} 선물할 거야. 키 {height}cm, {weight}kg야.",
            f"여자친구한테 {name} 사주려고. {height}cm, {weight}kg이면 사이즈가 어떻게 돼?",
        ][idx % 4]
        extra = vague if cond == "vague" else ("오버핏으로 골라줘" if cond == "fit" else "")
        if not extra:
            return base
        return base[:-1] + f". {extra}." if base.endswith(("?", ".")) else base + f" {extra}."

    def gift_height(weight: int) -> int:
        height = round(math.sqrt(weight / 22) * 100)
        return min(188, max(155, height))

    def pick_named(cands: list[dict], n: int = 4, block_uids=None, block_pids=None, block_subs=None) -> list[dict]:
        rng.shuffle(cands)
        chosen: list[dict] = []
        subs = set(block_subs or [])
        uids = set(block_uids or [])
        pids = set(block_pids or [])
        need = {"top": (n + 1) // 2, "bottom": n // 2}
        got = {"top": 0, "bottom": 0}

        def consider(c: dict, relax_cat: bool) -> None:
            if len(chosen) >= n:
                return
            if c["uid"] in uids or c["pid"] in pids or c["sub"] in subs or not take_user(c["uid"]):
                return
            if not relax_cat and got[c["cat"]] >= need[c["cat"]]:
                return
            chosen.append(c)
            subs.add(c["sub"])
            uids.add(c["uid"])
            pids.add(c["pid"])
            got[c["cat"]] += 1

        for c in cands:
            consider(c, False)
        if len(chosen) < n:
            for c in cands:
                consider(c, True)
        return chosen

    def pool_self(need_hist: str, bucket: str, meas: str | None, delta: int | None, cond_price: bool = True):
        found = []
        for uid, prof in profile.items():
            base = weight_of(uid)
            if base is None or not take_user(uid):
                continue
            wearer = base + (delta or 0)
            if not 42 <= wearer <= 110:
                continue
            for prod in sale:
                sub, cat = prod["subcategory"], prod["category"]
                if hist(uid, sub, cat) != need_hist:
                    continue
                if cond_price and not price_ok(uid, prod):
                    continue
                if sim_bucket(sim_count(prod["product_id"], wearer)) != bucket:
                    continue
                flags = None
                if need_hist == "same":
                    got = regular(uid, sub)
                    if meas in ("between", "outside"):
                        if not got:
                            continue
                        flags = neighbor_flags(got[0], prod.get("size_chart") or {}, PRIMARY[cat])
                        if not flags["ok"]:
                            continue
                        if meas == "between" and not (flags["between"] and not flags["near"]):
                            continue
                        if meas == "outside" and flags["between"]:
                            continue
                found.append({
                    "uid": uid, "pid": prod["product_id"], "name": label(prod),
                    "sub": sub, "cat": cat, "meas": meas or "n/a", "delta": delta,
                })
        return found

    combos = [
        ("A01", "same", "2+", "none", None, "between/outside"),
        ("A02", "same", "0", "vague", None, "between/outside"),
        ("A03", "same", "1", "fit", None, "between/outside"),
        ("A04", "other", "2+", "fit", None, None),
        ("A05", "other", "0", "none", None, None),
        ("A06", "other", "1", "vague", None, None),
        ("A07", "none", "2+", "vague", None, None),
        ("A08", "none", "0", "fit", None, None),
        ("A09", "none", "1", "none", None, None),
        ("A13", "same", "2+", "none", +5, "between/outside"),
        ("A14", "other", "0", "vague", -4, None),
    ]
    for code, need_hist, bucket, cond, delta, meas_mode in combos:
        if meas_mode:
            picked = []
            block_u, block_p, block_s = set(), set(), set()
            for meas in ("between", "outside"):
                raw = pool_self(need_hist, bucket, meas, delta)
                got = pick_named(raw, 2, block_u, block_p, block_s)
                if len(got) < 2:
                    raise SystemExit(f"{code} {meas} 후보 부족: {len(got)} / 풀 {len(raw)}")
                picked.extend(got)
                block_u.update(c["uid"] for c in got)
                block_p.update(c["pid"] for c in got)
                block_s.update(c["sub"] for c in got)
        else:
            raw = pool_self(need_hist, bucket, None, delta)
            picked = pick_named(raw, 4)
            if len(picked) < 4:
                raise SystemExit(f"{code} 후보 부족: {len(picked)} / 풀 {len(raw)}")
        base_i = {"A01": 0, "A02": 2, "A03": 4, "A04": 1, "A05": 3, "A06": 5, "A07": 6, "A08": 7, "A09": 0, "A13": 2, "A14": 4}[code]
        for i, c in enumerate(picked):
            special = "body_change" if delta else "none"
            query = line(c["name"], base_i + i, cond, delta)
            purpose = f"{code} 본인·이력 {need_hist}·비슷한 체형 {bucket}·조건 {cond}"
            if c["meas"] != "n/a":
                purpose += f"·실측 {c['meas']}"
            if delta:
                purpose += f"·체중 {delta:+d}kg"
            tags = {
                "group": "A", "combo": code, "wearer": "self", "hist": need_hist,
                "similar": bucket, "meas": c["meas"] if meas_mode else "n/a",
                "cond": cond, "match": "yes", "special": special,
                "product_id": c["pid"], "subcategory": c["sub"],
            }
            if delta:
                tags["body_change"] = f"{delta:+d}"
            add(c["uid"], query, purpose, tags)

    # A10–A12 선물. 받는 사람 몸무게로 비슷한 체형 수를 맞춘다.
    for code, bucket, cond in (("A10", "2+", "none"), ("A11", "0", "vague"), ("A12", "1", "fit")):
        buyers = [u for u in profile if take_user(u)]
        picked = []
        for _try in range(40):
            raw = []
            for prod in sale:
                hits = [w for w in range(48, 92) if sim_bucket(sim_count(prod["product_id"], float(w))) == bucket]
                if not hits:
                    continue
                hit = rng.choice(hits)
                rng.shuffle(buyers)
                uid = next((u for u in buyers if price_ok(u, prod)), None)
                if uid is None:
                    continue
                raw.append({
                    "uid": uid, "pid": prod["product_id"], "name": label(prod),
                    "sub": prod["subcategory"], "cat": prod["category"],
                    "weight": hit, "height": gift_height(hit),
                })
            got = pick_named(raw, 4)
            if len(got) >= 4 and len({c["weight"] for c in got}) >= 2:
                picked = got
                break
        if len(picked) < 4:
            raise SystemExit(f"{code} 선물 후보 부족 {len(picked)}")
        for i, c in enumerate(picked):
            query = gift_line(c["name"], c["height"], c["weight"], cond, i)
            tags = {
                "group": "A", "combo": code, "wearer": "gift", "hist": "n/a",
                "similar": bucket, "meas": "n/a", "cond": cond, "match": "yes",
                "special": "none", "product_id": c["pid"], "subcategory": c["sub"],
            }
            add(c["uid"], query, f"{code} 선물 {c['height']}cm/{c['weight']}kg·비슷한 체형 {bucket}·조건 {cond}", tags)

    # A15 맞는 상품 없음. 같은 종류 이력은 있고, 없는 색 + 최저가보다 낮은 예산.
    a15 = []
    for uid in profile:
        if not take_user(uid):
            continue
        for sub in subs_of(uid):
            cat = "top" if sub in TOP else "bottom"
            if hist(uid, sub, cat) != "same":
                continue
            a15.append((uid, sub, cat))
    rng.shuffle(a15)
    seen_sub, seen_uid = set(), set()
    picked15 = []
    for uid, sub, cat in a15:
        if sub in seen_sub or uid in seen_uid or not take_user(uid):
            continue
        picked15.append((uid, sub, cat))
        seen_sub.add(sub)
        seen_uid.add(uid)
        if len(picked15) == 4:
            break
    if len(picked15) < 4:
        raise SystemExit(f"A15 부족 {len(picked15)}")
    missing_colors = ["민트", "보라", "골드", "라벤더"]
    color_ko = {
        "black": "블랙", "white": "화이트", "gray": "그레이", "grey": "그레이",
        "navy": "네이비", "blue": "블루", "brown": "브라운", "beige": "베이지",
        "ivory": "아이보리", "khaki": "카키", "pink": "핑크", "red": "레드",
        "green": "그린", "yellow": "옐로", "orange": "오렌지", "purple": "퍼플",
        "mint": "민트", "gold": "골드", "lavender": "라벤더",
    }
    a15_asks = [
        "{color}색 {sub} {cap:,}원 이하로 찾아줘. 그 예산은 꼭 지켜줘.",
        "{color} {sub} 보고 있는데 {cap:,}원보다 비싸면 안 돼.",
        "{color}색 {sub} {cap:,}원 넘지 않는 거 있어?",
        "{sub} 사려는데 색은 {color}색, 가격은 {cap:,}원 이하만.",
    ]
    for i, (uid, sub, cat) in enumerate(picked15):
        color = missing_colors[i]
        floor = min(p["price"] for p in sale if p["subcategory"] == sub)
        cap = min(15000, floor - 1000)
        if any(color in " ".join(color_ko.get(str(x).lower(), str(x)) for x in (p.get("colors") or [])) or color in p["name"]
               for p in sale if p["subcategory"] == sub and p["price"] <= cap):
            raise SystemExit(f"A15 {color} {sub} {cap}원이 판매 상품과 겹칩니다")
        query = a15_asks[i].format(color=color, sub=SUB_KO[sub], cap=cap)
        add(uid, query, f"A15 본인·같은 종류 이력·{color}·{cap}원 이하라 맞는 상품 없음", {
            "group": "A", "combo": "A15", "wearer": "self", "hist": "same",
            "similar": "n/a", "meas": "n/a", "cond": "none", "match": "no",
            "special": "none", "subcategory": sub,
        })

    # B. 경계
    def b_add(c, code, purpose, **tags):
        add(c["uid"], c["query"], purpose, {"group": "B", "combo": code, "product_id": c.get("pid", ""), **tags})

    # 비슷한 체형 경계: 가장 가까운 리뷰어가 정확히 5kg, 6kg
    boundary = {5.0: [], 6.0: []}
    for uid in profile:
        base = weight_of(uid)
        if base is None or not take_user(uid):
            continue
        for prod in sale:
            if not price_ok(uid, prod):
                continue
            gap = closest(prod["product_id"], base)
            if gap in boundary:
                boundary[gap].append({
                    "uid": uid, "pid": prod["product_id"], "name": label(prod),
                    "sub": prod["subcategory"], "cat": prod["category"], "gap": gap,
                })
    for gap, n_need, note in ((5.0, 2, "5kg"), (6.0, 2, "6kg")):
        got = pick_named(boundary[gap], n_need)
        if len(got) < n_need:
            raise SystemExit(f"경계 {note} 부족 {len(got)} / 풀 {len(boundary[gap])}")
        for i, c in enumerate(got):
            c["query"] = line(c["name"], i + 1, "none", None)
            b_add(c, "B-sim", f"가장 가까운 리뷰어와 몸무게 차이 {note}",
                  wearer="self", hist=hist(c["uid"], c["sub"], c["cat"]),
                  similar="boundary", meas="n/a", cond="none", match="yes", special="none",
                  subcategory=c["sub"], boundary=note)

    # 실측 경계
    near_pool, mid_pool = [], []
    for uid in profile:
        if not take_user(uid):
            continue
        for sub in subs_of(uid):
            got = regular(uid, sub)
            if not got:
                continue
            cat = "top" if sub in TOP else "bottom"
            for prod in sale:
                if prod["subcategory"] != sub or not price_ok(uid, prod):
                    continue
                flags = neighbor_flags(got[0], prod.get("size_chart") or {}, PRIMARY[cat])
                item = {"uid": uid, "pid": prod["product_id"], "name": label(prod), "sub": sub, "cat": cat}
                if flags["near"]:
                    near_pool.append(item)
                if flags["mid"] and flags["between"] and not flags["near"]:
                    mid_pool.append(item)
    for pool, note in ((near_pool, "사이즈 값과 ±0.5"), (mid_pool, "두 사이즈 정가운데")):
        got = pick_named(pool, 2)
        if len(got) < 2:
            raise SystemExit(f"실측 경계 {note} 부족 {len(got)}")
        for i, c in enumerate(got):
            c["query"] = line(c["name"], i + 3, "none", None)
            b_add(c, "B-meas", f"이력 실측이 {note}",
                  wearer="self", hist="same", similar=sim_bucket(sim_count(c["pid"], weight_of(c["uid"]))),
                  meas="boundary", cond="none", match="yes", special="none", subcategory=c["sub"], boundary=note)

    # 근거 양: 같은 종류 정사이즈 이력 1 + 비슷한 체형 리뷰 0 = 1건, +1 = 2건
    ev = {1: [], 2: []}
    for uid in profile:
        base = weight_of(uid)
        if base is None or not take_user(uid):
            continue
        for sub in subs_of(uid):
            if regular(uid, sub) is None:
                continue
            cat = "top" if sub in TOP else "bottom"
            for prod in sale:
                if prod["subcategory"] != sub or not price_ok(uid, prod):
                    continue
                n = 1 + sim_count(prod["product_id"], base)
                if n in ev:
                    ev[n].append({"uid": uid, "pid": prod["product_id"], "name": label(prod), "sub": sub, "cat": cat, "n": n})
    for n in (1, 2):
        got = pick_named(ev[n], 2)
        if len(got) < 2:
            raise SystemExit(f"근거 {n}건 부족 {len(got)}")
        for i, c in enumerate(got):
            c["query"] = line(c["name"], i + 5, "none", None)
            b_add(c, "B-evidence", f"같은 종류 정사이즈 이력과 비슷한 체형 리뷰를 합쳐 {n}건",
                  wearer="self", hist="same", similar=sim_bucket(n - 1), meas="n/a",
                  cond="none", match="yes", special="none", subcategory=c["sub"], evidence_n=str(n))

    # 단종 재구매
    disc_items = []
    for uid, items in buys.items():
        if not take_user(uid):
            continue
        for it in items:
            if it["product_id"] in disc:
                prod = by_id[it["product_id"]]
                disc_items.append({"uid": uid, "pid": prod["product_id"], "name": label(prod), "sub": prod["subcategory"], "cat": prod["category"]})
    rng.shuffle(disc_items)
    picked, uids, pids = [], set(), set()
    for c in disc_items:
        if c["uid"] in uids or c["pid"] in pids or not take_user(c["uid"]):
            continue
        picked.append(c)
        uids.add(c["uid"])
        pids.add(c["pid"])
        if len(picked) == 3:
            break
    if len(picked) < 3:
        raise SystemExit("단종 재구매 부족")
    asks = [
        "예전에 산 {name} 또 사고 싶은데, 아직 있어?",
        "{name} 예전에 잘 입었거든. 같은 거 다시 살 수 있나?",
        "전에 주문했던 {name} 재입고됐어? 같은 사이즈로 사고 싶어.",
    ]
    for i, c in enumerate(picked):
        c["query"] = asks[i].format(name=c["name"])
        b_add(c, "B-disc", "산 적 있는 단종 상품을 다시 요청",
              wearer="self", hist=hist(c["uid"], c["sub"], c["cat"]), similar="n/a", meas="n/a",
              cond="none", match="yes", special="discontinued", subcategory=c["sub"])

    # 조건 없음 추가 2: 최저가보다 낮은 예산
    extra_no = []
    for uid in profile:
        if not take_user(uid):
            continue
        owned = subs_of(uid)
        for sub in (TOP | BOTTOM) - owned:
            cat = "top" if sub in TOP else "bottom"
            if hist(uid, sub, cat) == "same":
                continue
            floor = min(p["price"] for p in sale if p["subcategory"] == sub)
            extra_no.append((uid, sub, cat, floor))
    rng.shuffle(extra_no)
    got_no, uids = [], set()
    for uid, sub, cat, floor in extra_no:
        if uid in uids or not take_user(uid):
            continue
        cap = min(12000, floor - 1000)
        got_no.append((uid, sub, cat, cap))
        uids.add(uid)
        if len(got_no) == 2:
            break
    if len(got_no) < 2:
        raise SystemExit("추가 match=no 부족")
    for uid, sub, cat, cap in got_no:
        query = f"{SUB_KO[sub]} {cap:,}원 아래로 하나 있어? 그 예산 넘으면 안 돼."
        add(uid, query, f"B 가격 상한 {cap}원이라 판매 상품이 없음", {
            "group": "B", "combo": "B-nomatch", "wearer": "self", "hist": hist(uid, sub, cat),
            "similar": "n/a", "meas": "n/a", "cond": "none", "match": "no",
            "special": "none", "product_id": "", "subcategory": sub,
        })

    # 체형 변화 경계: 변화 전 비슷한 체형 0, 반영 후 2+
    flips = []
    for uid in profile:
        base = weight_of(uid)
        if base is None or not take_user(uid):
            continue
        for prod in sale:
            if not price_ok(uid, prod):
                continue
            for delta in (3, 4, 5, 6, 7, 8, -3, -4, -5, -6, -7, -8):
                before = sim_count(prod["product_id"], base)
                after = sim_count(prod["product_id"], base + delta)
                if not 42 <= base + delta <= 110:
                    continue
                if before == 0 and after >= 2:
                    flips.append({
                        "uid": uid, "pid": prod["product_id"], "name": label(prod),
                        "sub": prod["subcategory"], "cat": prod["category"], "delta": delta,
                        "before": before, "after": after,
                    })
                    break
    got = pick_named(flips, 3)
    if len(got) < 3:
        raise SystemExit(f"체형 변화 경계 부족 {len(got)} / 풀 {len(flips)}")
    for i, c in enumerate(got):
        c["query"] = line(c["name"], i + 6, "none", c["delta"])
        b_add(c, "B-flip", f"체중 {c['delta']:+d}kg 반영 전 비슷한 체형 0개, 반영 후 {c['after']}개",
              wearer="self", hist=hist(c["uid"], c["sub"], c["cat"]),
              similar=sim_bucket(c["after"]), meas="n/a", cond="none", match="yes",
              special="body_change", subcategory=c["sub"], body_change=f"{c['delta']:+d}")

    # C. 임의 20. 사용자가 이미 산 종류로, 상의·하의가 전체의 반반에 가깝게.
    top_q = [
        "다음 주 출근인데 입을 만한 {sub} 하나만 골라줘.",
        "환절기라 아침저녁으로 쌀쌀해. {sub} 하나 추천해줘.",
        "면접 보러 가는데 {sub} 단정한 걸로 하나.",
        "겨울 코트 안에 받쳐 입을 {sub} 추천해줘.",
        "소개팅에 입고 갈 {sub} 있어? 색은 무난한 걸로.",
        "주말에 아버지랑 밥 먹는데 {sub} 너무 젊어 보이지만 않게.",
        "출장 가방에 넣을 {sub} 구김 덜 가는 걸로 하나.",
        "사진 찍는 날이라 {sub} 얼굴에 안 뜨는 색으로.",
        "갑자기 약속 생겼어. 지금 살 수 있는 {sub} 하나만.",
        "옷장에 {owned}가 있거든. 같은 핏에 색만 다른 {sub} 봐줘.",
        "회의가 길어질 것 같은데 {sub} 편한 걸로 하나.",
        "이번 주말에 친척 모임이야. {sub} 너무 화려하지만 않게.",
        "아침 출근이 빨라서 {sub} 손이 덜 가는 걸로.",
        "실내 난방이 세서 {sub} 안에 입기 좋은 걸로.",
        "팀 회식인데 {sub} 새로 하나 사려고.",
        "내일 발표가 있어. {sub} 단정하게 보이는 걸로.",
        "주말에 서점 갈 건데 {sub} 가볍게 걸칠 거 있어?",
        "가을 나들이에 입을 {sub} 추천해줘.",
        "회사 에어컨이 세서 {sub} 하나 더 사둘까 해.",
        "친구 전시회에 갈 건데 {sub} 무난한 거로.",
    ]
    bot_q = [
        "출근할 때 입을 {sub} 하나만 골라줘.",
        "이번 주말 데이트에 {sub} 새로 사려고. 무난한 거로.",
        "결혼식 하객으로 가는데 {sub} 너무 캐주얼하지만 않으면 좋겠어.",
        "여행 갈 때 챙길 {sub} 편한 걸로 하나.",
        "비 오는 날 입을 {sub} 있어? 젖어도 덜 티 나는 걸로.",
        "세탁 자주 할 거라 {sub} 관리 편한 걸로.",
        "친구 결혼식 끝나고 저녁 모임이야. {sub} 하나로 버틸 수 있게.",
        "운동 끝나고 바로 나갈 거라 {sub} 하나면 좋겠어.",
        "허벅지가 좀 끼는 편인데 {sub} 사이즈 어떻게 해야 돼?",
        "옷장에 {owned}가 있거든. 비슷한데 색만 다른 {sub} 봐줘.",
        "주말에 차 타고 멀리 가는데 {sub} 편한 걸로.",
        "오후에 카페 갈 거라 {sub} 하나만.",
        "회사 캐주얼 데이라 {sub} 사려고.",
        "저녁에 친구 만나는데 {sub} 너무 격식 차리진 않게.",
        "이번 달에는 {sub} 하나만 살 거야. 실패 없는 걸로.",
        "걸어 다닐 일이 많아서 {sub} 활동하기 편한 걸로.",
        "봄에 입을 {sub} 미리 볼까 해.",
        "주말에 장 보러 다니는데 {sub} 하나 추천해줘.",
        "퇴근하고 바로 약속이라 {sub} 출근할 때도 되는 걸로.",
        "옷이 다 비슷비슷해서 {sub} 색 다른 걸로 하나.",
    ]
    def cat_of(sub: str) -> str:
        return "top" if sub in TOP else "bottom"

    n_top = sum(1 for c in cases if cat_of(c["tags"]["subcategory"]) == "top")
    need_top = max(0, min(20, 50 - n_top))
    need_bot = 20 - need_top
    made = {"top": 0, "bottom": 0}
    c_users = [uid for uid in profile if take_user(uid) and buys[uid]]
    rng.shuffle(c_users)
    for uid in c_users:
        if made["top"] >= need_top and made["bottom"] >= need_bot:
            break
        owned = [by_id[i["product_id"]] for i in buys[uid] if i["product_id"] in by_id]
        rng.shuffle(owned)
        for prod in owned:
            cat = prod["category"]
            if made[cat] >= (need_top if cat == "top" else need_bot):
                continue
            sub = prod["subcategory"]
            tmpl = (top_q if cat == "top" else bot_q)[made[cat]]
            query = tmpl.format(sub=SUB_KO[sub], owned=label(prod))
            add(uid, query, "임의 입력. 축은 실행 뒤에 분류", {
                "group": "C", "combo": f"C{sum(made.values()) + 1:02d}", "wearer": "self",
                "hist": hist(uid, sub, cat), "similar": "unspecified",
                "meas": "n/a", "cond": "none", "match": "yes", "special": "none",
                "subcategory": sub,
            })
            made[cat] += 1
            break
    if sum(made.values()) < 20:
        raise SystemExit(f"임의 입력 부족 {made}")

    if len(cases) != 100:
        raise SystemExit(f"건수 {len(cases)}")
    over = [uid for uid, n in used.items() if n > 2]
    if over:
        raise SystemExit(f"사용자 2회 초과 {over[:5]}")
    queries = [c["query"] for c in cases]
    if len(set(queries)) != 100:
        raise SystemExit("질문 문장이 겹칩니다")

    def cat_of(sub: str) -> str:
        return "top" if sub in TOP else "bottom"

    combo_n = Counter(c["tags"]["combo"] for c in cases)
    for code in [f"A{i:02d}" for i in range(1, 16)]:
        if combo_n[code] != 4:
            raise SystemExit(f"{code} {combo_n[code]}건")
    if sum(1 for c in cases if c["tags"]["group"] == "B") != 20:
        raise SystemExit("B 건수")
    if sum(1 for c in cases if c["tags"]["group"] == "C") != 20:
        raise SystemExit("C 건수")
    for code in ("A01", "A02", "A03", "A13"):
        rows = [c for c in cases if c["tags"]["combo"] == code]
        meas = [c["tags"]["meas"] for c in rows]
        if meas.count("between") != 2 or meas.count("outside") != 2:
            raise SystemExit(f"{code} 실측 {meas}")
        if len({c["user_id"] for c in rows}) != 4 or len({c["tags"]["subcategory"] for c in rows}) != 4:
            raise SystemExit(f"{code} 사용자·종류 중복")
    for c in cases:
        Case.model_validate(c)
        tags = c["tags"]
        parsed = wearer_weight(c["query"], profile[c["user_id"]])
        if tags["wearer"] == "gift":
            if not str(parsed["source"]).startswith("질문") or not 42 <= parsed["weight_kg"] <= 95:
                raise SystemExit(f"{c['case_id']} 선물 몸무게 {parsed} / {c['query']}")
            if tags["hist"] != "n/a" or tags["meas"] != "n/a" or tags["special"] != "none":
                raise SystemExit(f"{c['case_id']} 선물 축")
        if tags.get("body_change") or tags.get("special") == "body_change":
            if "변화" not in str(parsed["source"]):
                raise SystemExit(f"{c['case_id']} 체중 변화 파싱 {parsed} / {c['query']}")
            if tags["wearer"] != "self":
                raise SystemExit(f"{c['case_id']} 선물+체중변화")
        if tags["meas"] in ("between", "outside") and tags["hist"] != "same":
            raise SystemExit(f"{c['case_id']} 이력 없는 실측")
        if tags["special"] == "discontinued" and tags["match"] == "no":
            raise SystemExit(f"{c['case_id']} 단종+조건없음")
        pid = tags.get("product_id")
        if pid:
            prod = by_id[pid]
            if prod["name"] not in c["query"]:
                raise SystemExit(f"{c['case_id']} 상품명 없음")
            if tags["similar"] not in ("n/a", "unspecified", "boundary"):
                got = sim_bucket(sim_count(pid, float(parsed["weight_kg"])))
                if got != tags["similar"]:
                    raise SystemExit(f"{c['case_id']} 비슷한 체형 {tags['similar']} != {got}")
            if tags["meas"] in ("between", "outside"):
                got = regular(c["user_id"], prod["subcategory"])
                flags = neighbor_flags(got[0], prod.get("size_chart") or {}, PRIMARY[prod["category"]])
                ok = flags["between"] and not flags["near"] if tags["meas"] == "between" else not flags["between"]
                if not ok:
                    raise SystemExit(f"{c['case_id']} 실측 불일치")
        if tags["special"] == "discontinued":
            prod = by_id[tags["product_id"]]
            bought = any(i["product_id"] == prod["product_id"] for i in buys[c["user_id"]])
            if prod.get("status") != "discontinued" or not bought:
                raise SystemExit(f"{c['case_id']} 단종 아님")
        if tags["match"] == "no":
            sub = tags["subcategory"]
            cap = None
            m = re.search(r"(\d{1,3}(?:,\d{3})+)원", c["query"])
            if m:
                cap = int(m.group(1).replace(",", ""))
            for prod in sale:
                if prod["subcategory"] != sub:
                    continue
                if cap is not None and prod["price"] > cap:
                    continue
                text = " ".join(str(x) for x in (prod.get("colors") or [])) + " " + prod["name"]
                if any(word in c["query"] and word in text for word in ("민트", "보라", "골드", "라벤더", "mint", "purple", "gold", "lavender")):
                    raise SystemExit(f"{c['case_id']} 조건 맞는 상품 {prod['product_id']}")
                if cap is not None and prod["price"] <= cap and not any(k in c["query"] for k in ("민트", "보라", "골드", "라벤더")):
                    raise SystemExit(f"{c['case_id']} 가격 안 상품 {prod['product_id']}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "batch100_v1.jsonl").write_text(
        "\n".join(json.dumps(c, ensure_ascii=False) for c in cases) + "\n", encoding="utf-8")

    lines = ["# 묶음 100 확인 목록", "", "어색한 질문 번호를 알려 주세요. 그 번호만 다시 씁니다.", ""]
    for c in cases:
        prof = profile[c["user_id"]]
        who = f"{prof.get('height_cm')}cm {prof.get('weight_kg')}kg"
        lines.append(f"{int(c['case_id'].split('-')[1])}. {c['user_id']} · {who} · {c['query']} · {c['purpose']}")
    (OUT_DIR / "review_list.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"cases {len(cases)} users {sum(1 for n in used.values() if n)} max {max(used.values())}")
    print("groups", {g: sum(1 for c in cases if c['tags']['group'] == g) for g in 'ABC'})


if __name__ == "__main__":
    main()
