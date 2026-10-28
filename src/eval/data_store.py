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
        color: str | None = None,
        min_price: float | None = None,
        max_price: float | None = None,
        brand: str | None = None,
        fit: str | None = None,
        size: str | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for p in self.products.values():
            if category and (p.category or "").lower() != category.lower():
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
            out.append(
                {
                    "product_id": p.product_id,
                    "name": p.name,
                    "brand": p.brand,
                    "category": p.category,
                    "price": p.price,
                    "currency": p.currency,
                    "colors": p.colors,
                    "fit": p.fit,
                    "rating": p.rating,
                    "sizes": p.sizes,
                }
            )
            if len(out) >= limit:
                break
        return out


def _load_json_list(path: str | Path) -> list[dict[str, Any]]:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{p} must be a JSON array")
    return data
