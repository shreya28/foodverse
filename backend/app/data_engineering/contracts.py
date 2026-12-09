"""Data contracts: what each ingestion source must send, and where it comes from.

A contract is a versioned Pydantic model plus source metadata. Records are cleaned
(`processing.clean_*`), then validated against the contract; anything that fails is quarantined,
never silently dropped or loaded.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

CUISINES = ("south_indian", "north_indian", "biryani", "chinese", "italian", "fast_food", "healthy", "desserts", "beverages", "street_food")
CATEGORIES = ("meal", "snack", "dessert", "beverage", "breakfast")
SLOTS = ("breakfast", "lunch", "evening", "dinner", "late_night")


class NutritionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    calories: int = Field(ge=0, le=3000)
    protein_g: float = Field(ge=0, le=200)
    carbs_g: float = Field(ge=0, le=500)
    fat_g: float = Field(ge=0, le=300)
    fibre_g: float = Field(default=0, ge=0, le=100)
    ingredients: list[str] = Field(default_factory=list, max_length=40)
    allergens: list[str] = Field(default_factory=list, max_length=20)
    source_type: Literal["estimate", "verified"] = "estimate"
    source_note: str = Field(default="", max_length=300)

    @field_validator("source_note")
    @classmethod
    def _verified_needs_source(cls, v: str, info):
        if info.data.get("source_type") == "verified" and not v.strip():
            raise ValueError("verified nutrition must cite its source")
        return v


class FoodItemRecord(BaseModel):
    """Contract `catalogue.food_items` v1."""

    model_config = ConfigDict(extra="forbid")
    restaurant_slug: str = Field(min_length=2, max_length=120)
    name: str = Field(min_length=2, max_length=140)
    description: str = Field(default="", max_length=2000)
    cuisine: Literal[CUISINES]  # type: ignore[valid-type]
    category: Literal[CATEGORIES]  # type: ignore[valid-type]
    price: float = Field(gt=0, le=5000)
    image_url: HttpUrl
    diet: Literal["veg", "egg", "non_veg"]
    diet_tags: list[str] = Field(default_factory=list, max_length=10)
    flavour_tags: list[str] = Field(default_factory=list, max_length=10)
    spice_level: int = Field(ge=1, le=5)
    prep_minutes: int = Field(ge=1, le=180)
    meal_slots: list[Literal[SLOTS]] = Field(min_length=1)  # type: ignore[valid-type]
    rating: float | None = Field(default=None, ge=0, le=5)
    nutrition: NutritionRecord | None = None


class SurplusListingRecord(BaseModel):
    """Contract `last_call.listings` v1 (times are ISO 8601 with offset)."""

    model_config = ConfigDict(extra="forbid")
    restaurant_slug: str
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(default="", max_length=1000)
    item_name: str | None = None
    original_price: float = Field(gt=0)
    discounted_price: float = Field(gt=0)
    quantity_total: int = Field(gt=0, le=200)
    collect_from: str
    collect_until: str
    image_url: HttpUrl

    @field_validator("discounted_price")
    @classmethod
    def _cheaper(cls, v: float, info):
        if "original_price" in info.data and v >= info.data["original_price"]:
            raise ValueError("discounted_price must be below original_price")
        return v


@dataclass(frozen=True)
class Source:
    name: str
    contract: type[BaseModel]
    version: int
    origin: str
    owner: str
    freshness_hours: int  # data older than this is reported as stale by the quality monitor
    mode: Literal["demo", "authorised_external", "admin_upload"]


SOURCES: dict[str, Source] = {
    "catalogue.food_items": Source(
        "catalogue.food_items", FoodItemRecord, 1,
        origin="FoodVerse demo catalogue (backend/app/seed_data.py): fictional restaurants and dishes; "
               "nutrition values are typical-recipe estimates. Admins may also POST batches.",
        owner="FoodVerse platform team", freshness_hours=24 * 7, mode="demo",
    ),
    "last_call.listings": Source(
        "last_call.listings", SurplusListingRecord, 1,
        origin="Admin-uploaded surplus listings (POST /api/v1/admin/ingest/last_call.listings). "
               "No restaurant partner feed is connected.",
        owner="FoodVerse platform team", freshness_hours=24, mode="admin_upload",
    ),
}
