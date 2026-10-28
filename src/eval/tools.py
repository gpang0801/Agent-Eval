"""Read-only shopping tools + Anthropic tool schemas."""

from __future__ import annotations

from typing import Any, Callable

from eval.data_store import DataStore


def _not_found(kind: str, value: str) -> dict[str, Any]:
    return {"error": "NOT_FOUND", "kind": kind, "id": value}


class ToolRegistry:
    def __init__(self, store: DataStore) -> None:
        self.store = store
        self._handlers: dict[str, Callable[..., dict[str, Any] | list[Any]]] = {
            "search_products": self.search_products,
            "get_product_detail": self.get_product_detail,
            "get_product_reviews": self.get_product_reviews,
            "get_user_profile": self.get_user_profile,
            "get_user_interactions": self.get_user_interactions,
            "final_answer": self.final_answer,
        }

    def names(self) -> list[str]:
        return list(self._handlers.keys())

    def call(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any] | list[Any]:
        arguments = arguments or {}
        if name not in self._handlers:
            return {"error": "UNKNOWN_TOOL", "tool": name}
        try:
            return self._handlers[name](**arguments)
        except TypeError as e:
            return {"error": "ARGUMENT_ERROR", "message": str(e)}

    def search_products(
        self,
        category: str | None = None,
        color: str | None = None,
        min_price: float | None = None,
        max_price: float | None = None,
        brand: str | None = None,
        fit: str | None = None,
        size: str | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        items = self.store.search_products(
            category=category,
            color=color,
            min_price=min_price,
            max_price=max_price,
            brand=brand,
            fit=fit,
            size=size,
            limit=limit,
        )
        return {"products": items, "count": len(items)}

    def get_product_detail(self, product_id: str) -> dict[str, Any]:
        p = self.store.get_product(product_id)
        if not p:
            return _not_found("product", product_id)
        return p.model_dump()

    def get_product_reviews(self, product_id: str, limit: int = 10) -> dict[str, Any]:
        if product_id not in self.store.products:
            return _not_found("product", product_id)
        rows = [r.model_dump() for r in self.store.reviews_for(product_id, limit=limit)]
        return {"product_id": product_id, "reviews": rows, "count": len(rows)}

    def get_user_profile(self, user_id: str) -> dict[str, Any]:
        u = self.store.get_user(user_id)
        if not u:
            return _not_found("user", user_id)
        return u.model_dump()

    def get_user_interactions(
        self,
        user_id: str,
        event_type: str | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        if user_id not in self.store.users:
            return _not_found("user", user_id)
        rows = [
            i.model_dump()
            for i in self.store.interactions_for(
                user_id, event_type=event_type, limit=limit
            )
        ]
        return {"user_id": user_id, "interactions": rows, "count": len(rows)}

    def final_answer(
        self,
        message: str,
        recommendations: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        # Not a data tool — signals loop termination.
        return {
            "ok": True,
            "message": message,
            "recommendations": recommendations or [],
        }

    def anthropic_tool_schemas(self) -> list[dict[str, Any]]:
        """Export tool definitions for Anthropic Messages tool-use."""
        return [
            {
                "name": "search_products",
                "description": "Search products by optional filters. Returns a short product list.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "category": {"type": "string"},
                        "color": {"type": "string"},
                        "min_price": {"type": "number"},
                        "max_price": {"type": "number"},
                        "brand": {"type": "string"},
                        "fit": {"type": "string"},
                        "size": {"type": "string"},
                        "limit": {"type": "integer", "default": 10},
                    },
                    "additionalProperties": False,
                },
            },
            {
                "name": "get_product_detail",
                "description": "Get full normalized product fields including sizes.",
                "input_schema": {
                    "type": "object",
                    "properties": {"product_id": {"type": "string"}},
                    "required": ["product_id"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "get_product_reviews",
                "description": "Get reviews for a product.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "product_id": {"type": "string"},
                        "limit": {"type": "integer", "default": 10},
                    },
                    "required": ["product_id"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "get_user_profile",
                "description": "Get anonymized user profile fields available in the snapshot.",
                "input_schema": {
                    "type": "object",
                    "properties": {"user_id": {"type": "string"}},
                    "required": ["user_id"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "get_user_interactions",
                "description": "Get a user's interaction history (rental/purchase/review events).",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "user_id": {"type": "string"},
                        "event_type": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["user_id"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "final_answer",
                "description": "End the session with a user-facing recommendation message.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "message": {"type": "string"},
                        "recommendations": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {"product_id": {"type": "string"}},
                                "required": ["product_id"],
                            },
                        },
                    },
                    "required": ["message"],
                    "additionalProperties": False,
                },
            },
        ]
