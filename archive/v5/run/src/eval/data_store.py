"""Read-only Fixed Snapshot loader with schema validation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eval.schemas import Interaction, Product, Review, User


class DataStore:
    def __init__(
        self,
        products: list[Product],
        reviews: list[Review],
        users: list[User],
        interactions: list[Interaction],
    ) -> None:
        self.products = {p.product_id: p for p in products}
        self.reviews = reviews
        self.users = {u.user_id: u for u in users}
        self.interactions = interactions

    @classmethod
    def from_paths(
        cls,
        products_path: str | Path,
        reviews_path: str | Path,
        users_path: str | Path,
        interactions_path: str | Path,
    ) -> DataStore:
        products = [Product.model_validate(x) for x in _load_json_list(products_path)]
        reviews = [Review.model_validate(x) for x in _load_json_list(reviews_path)]
        users = [User.model_validate(x) for x in _load_json_list(users_path)]
        interactions = [
            Interaction.model_validate(x) for x in _load_json_list(interactions_path)
        ]
        return cls(products, reviews, users, interactions)

    @classmethod
    def from_config(cls, cfg: dict[str, Any], root: Path | None = None) -> DataStore:
        root = root or Path.cwd()
        data = cfg.get("data", {})
        return cls.from_paths(
            root / data["products"],
            root / data["reviews"],
            root / data["users"],
            root / data["interactions"],
        )

    def get_product(self, product_id: str) -> Product | None:
        return self.products.get(product_id)

    def get_user(self, user_id: str) -> User | None:
        return self.users.get(user_id)

    def reviews_for(self, product_id: str, limit: int = 10) -> list[Review]:
        rows = [r for r in self.reviews if r.product_id == product_id]
        return rows[:limit]

    def categories(self) -> list[str]:
        return sorted({p.category for p in self.products.values() if p.category})

    def subcategories(self) -> list[str]:
        return sorted({p.subcategory for p in self.products.values() if p.subcategory})

    def reviewer_info(self, review: Review) -> dict[str, Any]:
        """Public reviewer context shown with a review (no internal user id).

        Mirrors what shopping sites usually display next to a review:
        the reviewer's body profile and the size they bought.
        """
        info: dict[str, Any] = {}
        user = self.users.get(review.user_id or "")
        if user and user.profile:
            prof = user.profile.model_dump(exclude_none=True)
            for key in ("height_cm", "weight_kg", "body_type"):
                if key in prof:
                    info[key] = prof[key]
        for it in self.interactions:
            if it.user_id == review.user_id and it.product_id == review.product_id:
                if it.selected_size:
                    info["selected_size"] = it.selected_size
                break
        return info

    def interactions_for(
        self,
        user_id: str,
        event_type: str | None = None,
        limit: int | None = None,
    ) -> list[Interaction]:
        rows = [i for i in self.interactions if i.user_id == user_id]
        if event_type:
            rows = [i for i in rows if i.event_type == event_type]
        if limit is not None:
            rows = rows[:limit]
        return rows

    def search_products(
        self,
        *,
        category: str | None = None,
        subcategory: str | None = None,
        color: str | None = None,
        min_price: float | None = None,
        max_price: float | None = None,
        brand: str | None = None,
        fit: str | None = None,
        size: str | None = None,
        keyword: str | None = None,
        limit: int = 10,
        with_total: bool = False,
    ):
        out: list[dict[str, Any]] = []
        # shop-style "popular" ordering: most-reviewed first (deterministic)
        for p in sorted(self.products.values(), key=lambda x: (-(x.review_count or 0), x.product_id)):
            if getattr(p, "status", None) == "discontinued":
                continue
            if category and (p.category or "").lower() != category.lower():
                continue
            if subcategory and (p.subcategory or "").lower() != subcategory.lower():
                continue
            if brand and (p.brand or "").lower() != brand.lower():
                continue
            if fit and (p.fit or "").lower() != fit.lower():
                continue
            if color:
                colors = [c.lower() for c in p.colors]
                if color.lower() not in colors and not any(
                    color.lower() in c for c in colors
                ):
                    continue
            if min_price is not None and (p.price is None or p.price < min_price):
                continue
            if max_price is not None and (p.price is None or p.price > max_price):
                continue
            if size and size not in p.sizes:
                continue
            if keyword:
                ex = p.model_extra or {}
                hay = " ".join(str(v) for v in (p.name, p.description, ex.get("material"), ex.get("pattern"), ex.get("season"),
                                                 " ".join(map(str, (ex.get("details") or {}).values())),
                                                 " ".join(f"{k} {v}" for k, v in (ex.get("material_info") or {}).items())) if v)
                if not all(w in hay for w in keyword.split()):
                    continue
            out.append(
                {
                    "product_id": p.product_id,
                    "name": p.name,
                    "brand": p.brand,
                    "category": p.category,
                    "subcategory": p.subcategory,
                    "price": p.price,
                    "currency": p.currency,
                    "colors": p.colors,
                    "fit": p.fit,
                    "rating": p.rating,
                    "sizes": p.sizes,
                    "pattern": (p.model_extra or {}).get("pattern"),
                    "season": (p.model_extra or {}).get("season"),
                    "review_count": p.review_count,
                }
            )
        total = len(out)
        out = out[:limit]
        return (out, total) if with_total else out


def _load_json_list(path: str | Path) -> list[dict[str, Any]]:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{p} must be a JSON array")
    return data
