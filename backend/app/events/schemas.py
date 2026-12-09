"""Event types and their payload contracts.

Each event type has a versioned Pydantic payload model. `emit()` refuses payloads that do not
validate, so every stored event matches its contract. Payloads carry IDs and numbers only: no
names, emails or free text.
"""

import uuid
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class EventType(StrEnum):
    FOOD_VIEWED = "FOOD_VIEWED"
    FOOD_SAVED = "FOOD_SAVED"
    FOOD_UNSAVED = "FOOD_UNSAVED"
    RECOMMENDATION_SHOWN = "RECOMMENDATION_SHOWN"
    RECOMMENDATION_CLICKED = "RECOMMENDATION_CLICKED"
    RECOMMENDATION_SELECTED = "RECOMMENDATION_SELECTED"
    RECOMMENDATION_DISMISSED = "RECOMMENDATION_DISMISSED"
    RECOMMENDATION_RATED = "RECOMMENDATION_RATED"
    EXPENSE_RECORDED = "EXPENSE_RECORDED"
    BUDGET_THRESHOLD_REACHED = "BUDGET_THRESHOLD_REACHED"
    SURPLUS_LISTING_CREATED = "SURPLUS_LISTING_CREATED"
    SURPLUS_LISTING_EXPIRING = "SURPLUS_LISTING_EXPIRING"
    SURPLUS_RESERVED = "SURPLUS_RESERVED"
    EXPERIENCE_BOOKED = "EXPERIENCE_BOOKED"


class _Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FoodPayload(_Payload):
    food_item_id: uuid.UUID
    source: str = Field(default="", max_length=20)  # e.g. discover, crave_ai, home


class RecommendationPayload(_Payload):
    recommendation_id: uuid.UUID
    food_item_id: uuid.UUID
    rank: int = Field(ge=1, le=50)
    score: float = Field(ge=0, le=1)
    source: str = Field(max_length=20)
    model_version: str = Field(default="rules-v1", max_length=40)


class RatingPayload(_Payload):
    recommendation_id: uuid.UUID
    food_item_id: uuid.UUID
    vote: str = Field(pattern="^(up|down|chosen)$")


class ExpensePayload(_Payload):
    expense_id: uuid.UUID
    amount: float = Field(ge=0)
    category: str = Field(max_length=30)
    spent_on: str = Field(max_length=10)  # ISO date


class BudgetThresholdPayload(_Payload):
    period: str = Field(pattern="^(daily|monthly)$")
    threshold: float = Field(ge=0, le=2)  # share of the limit, e.g. 0.8 or 1.0
    spent: float = Field(ge=0)
    limit: float = Field(gt=0)


class SurplusPayload(_Payload):
    listing_id: uuid.UUID
    quantity: int = Field(ge=0)
    price: float = Field(ge=0)
    minutes_left: int | None = None


class ExperiencePayload(_Payload):
    booking_id: uuid.UUID
    experience_id: uuid.UUID
    group_size: int = Field(ge=1, le=100)


PAYLOADS: dict[EventType, tuple[int, type[_Payload]]] = {
    EventType.FOOD_VIEWED: (1, FoodPayload),
    EventType.FOOD_SAVED: (1, FoodPayload),
    EventType.FOOD_UNSAVED: (1, FoodPayload),
    EventType.RECOMMENDATION_SHOWN: (1, RecommendationPayload),
    EventType.RECOMMENDATION_CLICKED: (1, RecommendationPayload),
    EventType.RECOMMENDATION_SELECTED: (1, RecommendationPayload),
    EventType.RECOMMENDATION_DISMISSED: (1, RecommendationPayload),
    EventType.RECOMMENDATION_RATED: (1, RatingPayload),
    EventType.EXPENSE_RECORDED: (1, ExpensePayload),
    EventType.BUDGET_THRESHOLD_REACHED: (1, BudgetThresholdPayload),
    EventType.SURPLUS_LISTING_CREATED: (1, SurplusPayload),
    EventType.SURPLUS_LISTING_EXPIRING: (1, SurplusPayload),
    EventType.SURPLUS_RESERVED: (1, SurplusPayload),
    EventType.EXPERIENCE_BOOKED: (1, ExperiencePayload),
}

# The browser may report only these, and only about the signed-in student.
CLIENT_EVENTS = {EventType.FOOD_VIEWED, EventType.RECOMMENDATION_CLICKED, EventType.RECOMMENDATION_DISMISSED}
