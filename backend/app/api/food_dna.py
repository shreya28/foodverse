from collections import Counter
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.security import current_user
from app.models import Expense, FoodItem, FoodPreference, Recommendation, RecommendationFeedback, SavedFoodItem, User
from app.services.budget_engine import money

router = APIRouter(prefix="/api/food-dna", tags=["food-dna"])

Cuisine = Literal["south_indian", "north_indian", "biryani", "chinese", "italian", "fast_food", "healthy", "desserts", "beverages", "street_food"]
Category = Literal["meal", "snack", "dessert", "beverage", "breakfast"]
Allergen = Literal["peanut", "tree_nut", "dairy", "gluten", "egg", "soy", "shellfish", "fish", "sesame"]
Slot = Literal["breakfast", "lunch", "evening", "late_night"]


class FoodDnaIn(BaseModel):
    cuisines: list[Cuisine] = Field(default_factory=list, max_length=10)
    categories: list[Category] = Field(default_factory=list, max_length=5)
    diet_type: Literal["any", "vegetarian", "eggetarian", "vegan", "jain"] = "any"
    allergies: list[Allergen] = Field(default_factory=list, max_length=9)
    dislikes: list[str] = Field(default_factory=list, max_length=12)
    spice_level: int = Field(default=3, ge=1, le=5)
    budget_min: int = Field(default=60, ge=0, le=2000)
    budget_max: int = Field(default=200, ge=20, le=3000)
    meal_slots: list[Slot] = Field(default_factory=list, max_length=4)
    nutrition_priority: Literal["light", "balanced", "high_protein", "indulgent"] = "balanced"
    onboarding_completed: bool = True

    @model_validator(mode="after")
    def _check(self):
        if self.budget_max < self.budget_min:
            raise ValueError("The maximum budget must be at least the minimum.")
        self.dislikes = sorted({d.strip().lower()[:40] for d in self.dislikes if d.strip()})
        return self


def dna_payload(p: FoodPreference) -> dict:
    return {
        "cuisines": p.cuisines,
        "categories": p.categories,
        "diet_type": p.diet_type,
        "allergies": p.allergies,
        "dislikes": p.dislikes,
        "spice_level": p.spice_level,
        "budget_min": p.budget_min,
        "budget_max": p.budget_max,
        "meal_slots": p.meal_slots,
        "nutrition_priority": p.nutrition_priority,
        "onboarding_completed": p.onboarding_completed,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def _get_or_create(db: Session, user: User) -> FoodPreference:
    p = db.scalar(select(FoodPreference).where(FoodPreference.user_id == user.id))
    if p is None:
        p = FoodPreference(user_id=user.id)
        db.add(p)
        db.commit()
        db.refresh(p)
    return p


@router.get("")
def get_dna(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"food_dna": dna_payload(_get_or_create(db, user))}


@router.put("")
def put_dna(body: FoodDnaIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _get_or_create(db, user)
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    db.commit()
    db.refresh(p)
    return {"food_dna": dna_payload(p)}


@router.get("/insights")
def insights(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Behavioural side of Food DNA: computed from saves, choices, spend and recommendation history."""
    saved = list(
        db.scalars(
            select(FoodItem)
            .join(SavedFoodItem, SavedFoodItem.food_item_id == FoodItem.id)
            .where(SavedFoodItem.user_id == user.id)
            .options(selectinload(FoodItem.restaurant))
            .order_by(SavedFoodItem.created_at.desc())
        )
    )
    chosen = list(
        db.scalars(
            select(FoodItem)
            .join(Recommendation, Recommendation.food_item_id == FoodItem.id)
            .join(RecommendationFeedback, RecommendationFeedback.recommendation_id == Recommendation.id)
            .where(RecommendationFeedback.user_id == user.id, RecommendationFeedback.vote.in_(("up", "chosen")))
            .options(selectinload(FoodItem.restaurant))
        )
    )
    spent_items = list(
        db.scalars(
            select(FoodItem).join(Expense, Expense.food_item_id == FoodItem.id).where(Expense.user_id == user.id)
        )
    )
    signal = saved + chosen + spent_items
    cat_counts = Counter(i.category for i in signal)
    cuisine_counts = Counter(i.cuisine for i in signal)

    history_rows = db.execute(
        select(Recommendation, FoodItem)
        .join(FoodItem, FoodItem.id == Recommendation.food_item_id)
        .where(Recommendation.user_id == user.id)
        .order_by(Recommendation.created_at.desc())
        .limit(12)
    ).all()
    favourites = []
    seen = set()
    for i in saved + chosen:
        if i.id in seen:
            continue
        seen.add(i.id)
        favourites.append({"id": str(i.id), "name": i.name, "restaurant": i.restaurant.name, "image_url": i.image_url, "price": money(i.price), "cuisine": i.cuisine})

    return {
        "favourite_dishes": favourites[:8],
        "frequent_categories": [{"category": c, "count": n} for c, n in cat_counts.most_common(5)],
        "cuisine_affinity": [{"cuisine": c, "count": n} for c, n in cuisine_counts.most_common(6)],
        "recommendation_history": [
            {
                "id": str(rec.id),
                "created_at": rec.created_at.isoformat(),
                "source": rec.source,
                "score": round(rec.score * 100),
                "item": {"id": str(item.id), "name": item.name, "image_url": item.image_url, "price": money(item.price)},
                "feedback": rec.feedback.vote if rec.feedback else None,
            }
            for rec, item in history_rows
        ],
    }
