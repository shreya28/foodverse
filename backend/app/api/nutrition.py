"""Swiggy NutriLens: nutrition lookup and side-by-side comparison.

Seeded values are typical-recipe estimates and are labelled as such (source_type = 'estimate').
"""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import current_user
from app.models import FoodPreference, User
from app.services.availability_engine import resolve_now
from app.services.catalogue import item_availability, load_items, serialize_item
from app.services.preference_engine import DnaView, hard_constraint_violation, nutrition_score

router = APIRouter(prefix="/api/nutrition", tags=["nutrition"])

# Daily reference values used only to show "% of a day" bars (general adult reference, not advice).
REFERENCE = {"calories": 2000, "protein_g": 50, "carbs_g": 275, "fat_g": 70, "fibre_g": 28}


@router.get("/items")
def search(q: str | None = Query(default=None, max_length=80), db: Session = Depends(get_db), user: User = Depends(current_user)):
    now = resolve_now()
    items = [i for i in load_items(db) if i.nutrition]
    if q:
        words = q.lower().split()
        items = [i for i in items if all(w in f"{i.name} {i.cuisine} {i.restaurant.name} {' '.join(i.nutrition.ingredients)}".lower() for w in words)]
    items.sort(key=lambda i: i.name)
    return {"items": [serialize_item(i, item_availability(i, now)) for i in items[:60]], "reference": REFERENCE}


@router.get("/compare")
def compare(ids: str = Query(min_length=1, max_length=400), db: Session = Depends(get_db), user: User = Depends(current_user)):
    try:
        wanted = [uuid.UUID(x) for x in ids.split(",") if x.strip()]
    except ValueError:
        raise AppError(422, "validation_error", "Invalid dish ids.") from None
    if not 2 <= len(wanted) <= 4:
        raise AppError(422, "validation_error", "Pick between two and four dishes to compare.")
    now = resolve_now()
    by_id = {i.id: i for i in load_items(db)}
    items = [by_id[i] for i in wanted if i in by_id and by_id[i].nutrition]
    if len(items) < 2:
        raise AppError(404, "not_found", "Nutrition information is not available for these dishes.")
    dna = DnaView.from_model(db.scalar(select(FoodPreference).where(FoodPreference.user_id == user.id)))

    out = []
    for i in items:
        n = i.nutrition
        fit, _ = nutrition_score(i, dna.nutrition_priority)
        warning = hard_constraint_violation(i, dna)
        out.append({
            **serialize_item(i, item_availability(i, now)),
            "fit_score": round(fit * 100),
            "protein_per_100kcal": round(n.protein_g / max(n.calories, 1) * 100, 1),
            "rupees_per_10g_protein": round(float(i.price) / max(n.protein_g, 0.1) * 10, 1),
            "constraint_warning": {"diet": "Does not match your diet", "allergy": "Contains one of your allergens", "dislike": "Contains something you dislike"}.get(warning or ""),
        })

    def best(key, highest=True):
        vals = [(o[key] if key in o else o["nutrition"][key]) for o in out]
        target = max(vals) if highest else min(vals)
        return [o["id"] for o, v in zip(out, vals) if v == target]

    winners = {
        "lowest_calories": best("calories", highest=False),
        "highest_protein": best("protein_g"),
        "lowest_fat": best("fat_g", highest=False),
        "highest_fibre": best("fibre_g"),
        "best_value_protein": best("rupees_per_10g_protein", highest=False),
        "best_for_you": [max(out, key=lambda o: (o["constraint_warning"] is None, o["fit_score"]))["id"]],
    }
    return {"items": out, "winners": winners, "priority": dna.nutrition_priority, "reference": REFERENCE, "disclaimer": "Values are estimates for a typical serving of each recipe, not lab-verified. They are for comparison only and are not medical or dietary advice."}
