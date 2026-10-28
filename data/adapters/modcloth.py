"""Adapter: ModCloth clothing-fit JSON → Fixed Snapshot records (full or capped)."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from common import FIT_MAP, parse_height_cm, parse_weight_kg
from renttherunway import _norm_cat


def _iter_json_lines(path: Path) -> Iterable[dict[str, Any]]:
    with path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            yield json.loads(line)


def build_modcloth(
    raw_path: Path,
    *,
    full: bool = True,
    max_products: int | None = None,
    max_users: int | None = None,
    max_reviews_per_product: int | None = None,
) -> dict[str, list[dict[str, Any]]]:
    if full:
        max_products = None
        max_users = None
        max_reviews_per_product = None

    sizes_obs: dict[str, set[str]] = defaultdict(set)
    ratings: dict[str, list[float]] = defaultdict(list)
    cats: dict[str, str] = {}
    user_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    item_order: list[str] = []
    item_seen: set[str] = set()

    for r in _iter_json_lines(raw_path):
        iid = str(r.get("item_id")) if r.get("item_id") is not None else None
        uid_raw = r.get("user_id") or r.get("user_name")
        if not iid or uid_raw in (None, ""):
            continue
        uid = str(uid_raw)
        if iid not in item_seen:
            item_seen.add(iid)
            item_order.append(iid)
        cats[iid] = _norm_cat(str(r.get("category") or "tops"))
        if r.get("size") is not None:
            sizes_obs[iid].add(str(r.get("size")))
        for key in ("quality", "rating"):
            if r.get(key) not in (None, ""):
                try:
                    ratings[iid].append(float(r[key]))
                    break
                except (TypeError, ValueError):
                    pass
        user_rows[uid].append(r)

    if max_products is not None:
        freq = {iid: len(ratings.get(iid, [])) for iid in item_order}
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
        cat = cats.get(iid, "top")
        products.append(
            {
                "product_id": f"MOD_P_{iid}",
                "source": "modcloth",
                "source_product_id": iid,
                "name": f"ModCloth {cat.title()} #{iid}",
                "brand": "ModCloth",
                "category": cat,
                "subcategory": None,
                "price": None,
                "currency": "USD",
                "colors": [],
                "fit": None,
                "description": f"ModCloth item in category '{cat}'.",
                "rating": round(sum(rs) / len(rs), 2) if rs else None,
                "review_count": len(rs),
                "sizes": sorted(sizes_obs.get(iid, set()), key=lambda x: (len(x), x)),
            }
        )

    ranked = sorted(user_rows.items(), key=lambda kv: -len(kv[1]))
    if max_users is not None:
        ranked = ranked[:max_users]

    users: list[dict[str, Any]] = []
    reviews: list[dict[str, Any]] = []
    interactions: list[dict[str, Any]] = []
    review_count_by_product: dict[str, int] = defaultdict(int)

    for uid, urows in ranked:
        sample = urows[0]
        height = parse_height_cm(sample.get("height"))
        weight = parse_weight_kg(sample.get("weight"))
        body = sample.get("body type") or sample.get("body_type")
        safe = re.sub(r"[^A-Za-z0-9]", "", uid)[:24] or "anon"
        user_id = f"MOD_U_{safe}"
        profile = None
        if any(v is not None for v in (height, weight, body)):
            profile = {
                "height_cm": height,
                "weight_kg": weight,
                "body_type": str(body).lower() if body else None,
                "age": None,
            }
        users.append(
            {
                "user_id": user_id,
                "source": "modcloth",
                "source_user_id": uid,
                "profile": profile,
            }
        )
        for idx, r in enumerate(urows):
            iid = str(r.get("item_id"))
            if iid not in selected_items:
                continue
            pid = f"MOD_P_{iid}"
            fit = FIT_MAP.get(str(r.get("fit") or "").lower())
            rating = None
            for key in ("quality", "rating"):
                if r.get(key) not in (None, ""):
                    try:
                        rating = float(r[key])
                        break
                    except (TypeError, ValueError):
                        pass
            text = (r.get("review_text") or r.get("review_summary") or "").strip() or None
            selected_size = str(r.get("size")) if r.get("size") is not None else None
            date = r.get("review_date") or r.get("date")
            interactions.append(
                {
                    "interaction_id": f"MOD_I_{safe}_{iid}_{idx}",
                    "source": "modcloth",
                    "user_id": user_id,
                    "product_id": pid,
                    "event_type": "purchase",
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
                        "review_id": f"MOD_R_{safe}_{iid}_{idx}",
                        "source": "modcloth",
                        "product_id": pid,
                        "user_id": user_id,
                        "rating": rating,
                        "fit_feedback": fit,
                        "text": text[:600],
                        "created_at": str(date) if date else None,
                    }
                )
                review_count_by_product[pid] += 1

    return {
        "products": products,
        "users": users,
        "reviews": reviews,
        "interactions": interactions,
    }


def build_modcloth_subset(raw_path: Path, **kwargs: Any) -> dict[str, list[dict[str, Any]]]:
    kwargs.setdefault("full", False)
    return build_modcloth(raw_path, **kwargs)
