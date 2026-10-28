"""Adapter: Amazon Reviews 2023 (Amazon_Fashion) → Fixed Snapshot records.

Streams HuggingFace-hosted JSONL (McAuley-Lab/Amazon-Reviews-2023) without
committing raw dumps. Does not cross-join with other sources.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator
from urllib.request import Request, urlopen

HF_META = (
    "https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/"
    "resolve/main/raw/meta_categories/meta_Amazon_Fashion.jsonl"
)
HF_REVIEW = (
    "https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/"
    "resolve/main/raw/review_categories/Amazon_Fashion.jsonl"
)

APPAREL_KW = re.compile(
    r"\b(dress|dresses|shirt|shirts|top|tops|pant|pants|trouser|jeans|"
    r"blouse|skirt|sweater|hoodie|jacket|coat|polo|tee|t-shirt|legging|"
    r"short|shorts|gown|cardigan)\b",
    re.I,
)
COLOR_RE = re.compile(
    r"\b(black|white|navy|blue|red|green|beige|brown|pink|gray|grey|"
    r"purple|orange|yellow|ivory|cream|khaki|olive|burgundy|teal|"
    r"light blue|dark blue|dark indigo)\b",
    re.I,
)


def _iter_jsonl_url(url: str, *, max_lines: int | None = None) -> Iterator[dict[str, Any]]:
    req = Request(url, headers={"User-Agent": "Agent-Eval-adapter/1.0"})
    with urlopen(req, timeout=120) as resp:  # noqa: S310 — trusted public dataset URL
        n = 0
        for raw in resp:
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue
            n += 1
            if max_lines is not None and n >= max_lines:
                break


def _as_list(v: Any) -> list[Any]:
    if v is None:
        return []
    if isinstance(v, list):
        return v
    return [v]


def _parse_price(v: Any) -> float | None:
    if v is None or v == "None":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        m = re.search(r"(\d+(?:\.\d+)?)", str(v))
        return float(m.group(1)) if m else None


def _extract_colors(item: dict[str, Any]) -> list[str]:
    colors: list[str] = []
    details = item.get("details") or {}
    if isinstance(details, str):
        try:
            details = json.loads(details)
        except json.JSONDecodeError:
            details = {}
    for key in ("Color", "Colour", "color", "colour"):
        if key in details and details[key]:
            val = details[key]
            if isinstance(val, str):
                colors.extend([c.strip() for c in re.split(r"[,/|]", val) if c.strip()])
            elif isinstance(val, list):
                colors.extend([str(c).strip() for c in val if str(c).strip()])
    if not colors:
        title = item.get("title") or ""
        colors = sorted({m.group(0).lower() for m in COLOR_RE.finditer(title)})
    # de-dupe preserve order
    seen: set[str] = set()
    out: list[str] = []
    for c in colors:
        cl = c.lower()
        if cl not in seen:
            seen.add(cl)
            out.append(cl)
    return out[:6]


def _extract_sizes(item: dict[str, Any]) -> list[str]:
    details = item.get("details") or {}
    if isinstance(details, str):
        try:
            details = json.loads(details)
        except json.JSONDecodeError:
            details = {}
    for key in ("Size", "size", "Sizes"):
        if key in details and details[key]:
            val = details[key]
            if isinstance(val, str):
                parts = [p.strip() for p in re.split(r"[,/;|]", val) if p.strip()]
                return parts[:12]
            if isinstance(val, list):
                return [str(x).strip() for x in val if str(x).strip()][:12]
    return []


def _category_from_item(item: dict[str, Any]) -> tuple[str | None, str | None]:
    cats = [str(c) for c in _as_list(item.get("categories"))]
    blob = " ".join(cats + [item.get("title") or "", item.get("main_category") or ""])
    m = APPAREL_KW.search(blob)
    if not m:
        return None, None
    cat = m.group(1).lower()
    # normalize plurals
    mapping = {
        "dresses": "dress",
        "shirts": "top",
        "shirt": "top",
        "tops": "top",
        "tee": "top",
        "t-shirt": "top",
        "blouse": "top",
        "polo": "top",
        "sweater": "top",
        "hoodie": "top",
        "cardigan": "top",
        "pants": "pants",
        "pant": "pants",
        "trouser": "pants",
        "jeans": "pants",
        "legging": "pants",
        "shorts": "shorts",
        "short": "shorts",
        "skirt": "skirt",
        "jacket": "outerwear",
        "coat": "outerwear",
        "gown": "dress",
    }
    return mapping.get(cat, cat), (cats[-1] if cats else None)


def select_meta(
    *,
    max_scan: int = 80_000,
    max_products: int = 120,
) -> dict[str, dict[str, Any]]:
    """Return parent_asin → normalized product fields (pre-id)."""
    picked: dict[str, dict[str, Any]] = {}
    per_cat: dict[str, int] = defaultdict(int)
    cat_cap = max(8, max_products // 6)

    for item in _iter_jsonl_url(HF_META, max_lines=max_scan):
        parent = item.get("parent_asin") or item.get("asin")
        if not parent or parent in picked:
            continue
        category, subcategory = _category_from_item(item)
        if not category:
            continue
        if per_cat[category] >= cat_cap:
            continue
        title = (item.get("title") or "").strip()
        if len(title) < 8:
            continue
        price = _parse_price(item.get("price"))
        colors = _extract_colors(item)
        sizes = _extract_sizes(item)
        desc_parts = [str(x) for x in _as_list(item.get("description")) if x]
        features = [str(x) for x in _as_list(item.get("features")) if x]
        description = " ".join((desc_parts or features)[:3])[:500] or None
        rating = item.get("average_rating")
        try:
            rating_f = float(rating) if rating is not None else None
        except (TypeError, ValueError):
            rating_f = None
        rc = item.get("rating_number")
        try:
            review_count = int(rc) if rc is not None else None
        except (TypeError, ValueError):
            review_count = None

        picked[parent] = {
            "source_product_id": str(parent),
            "name": title[:200],
            "brand": item.get("store"),
            "category": category,
            "subcategory": subcategory,
            "price": price,
            "currency": "USD",
            "colors": colors,
            "fit": None,
            "description": description,
            "rating": rating_f,
            "review_count": review_count,
            "sizes": sizes,
        }
        per_cat[category] += 1
        if len(picked) >= max_products:
            break
    return picked


def collect_reviews_and_users(
    meta: dict[str, dict[str, Any]],
    *,
    max_scan: int = 400_000,
    max_reviews: int = 800,
    max_reviews_per_product: int = 8,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    wanted = set(meta.keys())
    per_prod: dict[str, int] = defaultdict(int)
    reviews: list[dict[str, Any]] = []
    interactions: list[dict[str, Any]] = []
    users: dict[str, dict[str, Any]] = {}

    for row in _iter_jsonl_url(HF_REVIEW, max_lines=max_scan):
        parent = row.get("parent_asin") or row.get("asin")
        if parent not in wanted:
            continue
        if per_prod[parent] >= max_reviews_per_product:
            continue
        uid_raw = row.get("user_id")
        if not uid_raw:
            continue
        uid = f"AMZ_U_{uid_raw[:16]}"
        pid = f"AMZ_P_{parent}"
        if uid not in users:
            users[uid] = {
                "user_id": uid,
                "source": "amazon",
                "source_user_id": str(uid_raw),
            }
        ts = row.get("timestamp") or row.get("sort_timestamp")
        created = None
        if isinstance(ts, (int, float)):
            # ms or s
            sec = ts / 1000 if ts > 10_000_000_000 else ts
            created = datetime.fromtimestamp(sec, tz=timezone.utc).date().isoformat()
        rating = row.get("rating")
        text = (row.get("text") or row.get("title") or "").strip() or None
        rid = f"AMZ_R_{parent}_{per_prod[parent]:03d}"
        reviews.append(
            {
                "review_id": rid,
                "source": "amazon",
                "product_id": pid,
                "user_id": uid,
                "rating": float(rating) if rating is not None else None,
                "fit_feedback": None,
                "text": (text[:600] if text else None),
                "created_at": created,
            }
        )
        interactions.append(
            {
                "interaction_id": f"AMZ_I_{parent}_{per_prod[parent]:03d}",
                "source": "amazon",
                "user_id": uid,
                "product_id": pid,
                "event_type": "review",
                "selected_size": None,
                "rating": float(rating) if rating is not None else None,
                "fit_feedback": None,
                "timestamp": created,
            }
        )
        per_prod[parent] += 1
        if len(reviews) >= max_reviews:
            break

    products = []
    for parent, p in meta.items():
        products.append(
            {
                "product_id": f"AMZ_P_{parent}",
                "source": "amazon",
                **p,
            }
        )
    return products, list(users.values()), reviews, interactions


def build_amazon_fashion_subset(
    *,
    max_products: int = 120,
    max_reviews: int = 800,
) -> dict[str, list[dict[str, Any]]]:
    meta = select_meta(max_products=max_products)
    products, users, reviews, interactions = collect_reviews_and_users(
        meta, max_reviews=max_reviews
    )
    # drop products with zero linked reviews to keep integrity tight? keep all products
    return {
        "products": products,
        "users": users,
        "reviews": reviews,
        "interactions": interactions,
    }


def write_partial(out_dir: Path, bundle: dict[str, list[dict[str, Any]]]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in bundle.items():
        path = out_dir / f"amazon_{name}.json"
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
