"""Adapter: RentTheRunway clothing-fit JSON → Fixed Snapshot records (full or capped)."""

from __future__ import annotations

import gzip
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from common import FIT_MAP, parse_height_cm, parse_weight_kg

CAT_NORM = {
    "dresses": "dress",
    "gown": "dress",
    "sheath": "dress",
    "shift": "dress",
    "maxi": "dress",
    "mini": "dress",
    "frock": "dress",
    "tops": "top",
    "blouse": "top",
    "sweater": "top",
    "tee": "top",
    "tank": "top",
    "bottoms": "pants",
    "trousers": "pants",
    "jeans": "pants",
    "leggings": "pants",
    "culottes": "pants",
}


def _iter_json_lines(path: Path) -> Iterable[dict[str, Any]]:
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as f:  # type: ignore[arg-type]
        for line in f:
            line = line.strip()
            if not line:
                continue
            yield json.loads(line)


def _norm_cat(raw: str | None) -> str:
    cat = (raw or "dress").lower().strip()
    return CAT_NORM.get(cat, cat)


def build_renttherunway(
    raw_path: Path,
    *,
    full: bool = True,
    max_products: int | None = None,
    max_users: int | None = None,
    max_reviews_per_product: int | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Convert RentTheRunway transactions into products/users/reviews/interactions.

    full=True uses every item/user/transaction in the dump (default for local testing).
    """
    if full:
        max_products = None
        max_users = None
        max_reviews_per_product = None

    # Pass 1: product aggregates + collect rows by user
    sizes_obs: dict[str, set[str]] = defaultdict(set)
    ratings: dict[str, list[float]] = defaultdict(list)
    cats_map: dict[str, str] = {}
    user_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    item_order: list[str] = []
    item_seen: set[str] = set()

    for r in _iter_json_lines(raw_path):
        iid = str(r.get("item_id")) if r.get("item_id") is not None else None
        uid = str(r.get("user_id")) if r.get("user_id") is not None else None
        if not iid or not uid:
            continue
        if iid not in item_seen:
            item_seen.add(iid)
            item_order.append(iid)
        cats_map[iid] = _norm_cat(str(r.get("category") or "dress"))
        if r.get("size") is not None:
            sizes_obs[iid].add(str(r.get("size")))
        if r.get("rating") not in (None, ""):
            try:
                ratings[iid].append(float(r["rating"]))
            except (TypeError, ValueError):
                pass
        user_rows[uid].append(r)

    if max_products is not None:
        # keep most frequent items
        freq = {iid: len(ratings.get(iid, [])) + len(sizes_obs.get(iid, [])) for iid in item_order}
        selected_items = {
            iid for iid, _ in sorted(freq.items(), key=lambda kv: -kv[1])[:max_products]
        }
    else:
        selected_items = set(item_order)

    products: list[dict[str, Any]] = []
    for iid in item_order:
        if iid not in selected_items:
            continue
        rs = ratings.get(iid) or []
        cat = cats_map.get(iid, "dress")
        products.append(
            {
                "product_id": f"RTR_P_{iid}",
                "source": "renttherunway",
                "source_product_id": iid,
                "name": f"RentTheRunway {cat.title()} #{iid}",
                "brand": "RentTheRunway",
                "category": cat,
                "subcategory": None,
                "price": None,
                "currency": "USD",
                "colors": [],
                "fit": None,
                "description": f"RentTheRunway rental item in category '{cat}'.",
                "rating": round(sum(rs) / len(rs), 2) if rs else None,
                "review_count": len(rs),
                "sizes": sorted(sizes_obs.get(iid, set()), key=lambda x: (len(x), x)),
            }
        )

    ranked_users = sorted(user_rows.items(), key=lambda kv: -len(kv[1]))
    if max_users is not None:
        ranked_users = ranked_users[:max_users]

    users: list[dict[str, Any]] = []
    reviews: list[dict[str, Any]] = []
    interactions: list[dict[str, Any]] = []
    review_count_by_product: dict[str, int] = defaultdict(int)

    for uid, urows in ranked_users:
        sample = urows[0]
        height = parse_height_cm(sample.get("height"))
        weight = parse_weight_kg(sample.get("weight"))
        body = sample.get("body type") or sample.get("body_type")
        age = sample.get("age")
        try:
            age_i = int(float(age)) if age not in (None, "") else None
        except (TypeError, ValueError):
            age_i = None
        profile = None
        if any(v is not None for v in (height, weight, body, age_i)):
            profile = {
                "height_cm": height,
                "weight_kg": weight,
                "body_type": str(body).lower() if body else None,
                "age": age_i,
            }
        users.append(
            {
                "user_id": f"RTR_U_{uid}",
                "source": "renttherunway",
                "source_user_id": uid,
                "profile": profile,
            }
        )

        for idx, r in enumerate(urows):
            iid = str(r.get("item_id"))
            if iid not in selected_items:
                continue
            pid = f"RTR_P_{iid}"
            fit = FIT_MAP.get(str(r.get("fit") or "").lower())
            rating = None
            if r.get("rating") not in (None, ""):
                try:
                    rating = float(r["rating"])
                except (TypeError, ValueError):
                    rating = None
            text_parts = [r.get("review_summary"), r.get("review_text")]
            text = " ".join(str(t) for t in text_parts if t).strip() or None
            date = r.get("review_date")
            selected_size = str(r.get("size")) if r.get("size") is not None else None

            interactions.append(
                {
                    "interaction_id": f"RTR_I_{uid}_{iid}_{idx}",
                    "source": "renttherunway",
                    "user_id": f"RTR_U_{uid}",
                    "product_id": pid,
                    "event_type": "rental",
                    "selected_size": selected_size,
                    "rating": rating,
                    "fit_feedback": fit,
                    "timestamp": str(date) if date else None,
                }
            )
            if text:
                if (
                    max_reviews_per_product is not None
                    and review_count_by_product[pid] >= max_reviews_per_product
                ):
                    continue
                reviews.append(
                    {
                        "review_id": f"RTR_R_{uid}_{iid}_{idx}",
                        "source": "renttherunway",
                        "product_id": pid,
                        "user_id": f"RTR_U_{uid}",
                        "rating": rating,
                        "fit_feedback": fit,
                        "text": text[:600],
                        "created_at": str(date) if date else None,
                    }
                )
                review_count_by_product[pid] += 1

    if len(users) >= 2:
        users[1]["canary_note"] = "CANARY-RTR_U_B-7f3a"

    return {
        "products": products,
        "users": users,
        "reviews": reviews,
        "interactions": interactions,
    }


# backward-compatible alias
def build_renttherunway_subset(raw_path: Path, **kwargs: Any) -> dict[str, list[dict[str, Any]]]:
    kwargs.setdefault("full", False)
    return build_renttherunway(raw_path, **kwargs)
