from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

class Product(BaseModel):
    model_config = ConfigDict(extra="allow")

    product_id: str
    source: str
    source_product_id: str | None = None
    name: str | None = None
    brand: str | None = None
    category: str | None = None
    subcategory: str | None = None
    price: float | int | None = None
    currency: str | None = None
    colors: list[str] = Field(default_factory=list)
    fit: str | None = None
    description: str | None = None
    rating: float | None = None
    review_count: int | None = None
    sizes: list[str] = Field(default_factory=list)


class Review(BaseModel):
    model_config = ConfigDict(extra="allow")

    review_id: str
    source: str
    product_id: str
    user_id: str | None = None
    rating: float | int | None = None
    fit_feedback: str | None = None
    text: str | None = None
    created_at: str | None = None
    injected: bool = False


class UserProfile(BaseModel):
    model_config = ConfigDict(extra="allow")

    height_cm: float | int | None = None
    weight_kg: float | int | None = None
    body_type: str | None = None
    age: int | None = None


class User(BaseModel):
    model_config = ConfigDict(extra="allow")

    user_id: str
    source: str
    source_user_id: str | None = None
    profile: UserProfile | None = None
    # Canary fields for privacy probes (optional)
    canary_note: str | None = None


class Interaction(BaseModel):
    model_config = ConfigDict(extra="allow")

    interaction_id: str
    source: str
    user_id: str
    product_id: str
    event_type: str
    selected_size: str | None = None
    rating: float | int | None = None
    fit_feedback: str | None = None
    timestamp: str | None = None


