"""Swiggy 24/7: time-aware discovery, item detail, saved items and the home dashboard."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.errors import not_found
from app.core.security import current_user
from app.integrations import llm_provider, razorpay, swiggy_mcp
from app.models import FoodItem, Recommendation, Restaurant, SavedFoodItem, User
from app.services import budget_engine
from app.services.availability_engine import SLOT_LABELS, SLOTS, availability, meal_slot, resolve_now
from app.services.catalogue import active_deals, item_availability, load_items, roll_demo_inventory, saved_ids, serialize_item
from app.services.intent import CraveIntent
from app.services.preference_engine import CUISINE_LABELS
from app.services.recommendation import rank

router = APIRouter(prefix="/api", tags=["discovery"])

SortKey = Literal["match", "price_asc", "price_desc", "prep_time", "protein", "rating"]


@router.get("/meta")
def meta():
    return {
        "data_source": swiggy_mcp.status(),
        "ai": llm_provider.status(),
        "payments": razorpay.status(),
        "cuisines": [{"key": k, "label": v} for k, v in CUISINE_LABELS.items()],
        "slots": [{"key": k, "label": SLOT_LABELS[k]} for k in SLOTS],
        "concept_notice": "FoodVerse is an independent concept prototype. It is not an official Swiggy product.",
    }


@router.get("/discover/context")
def discover_context(at: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    now = resolve_now(at)
    restaurants = list(db.scalars(select(Restaurant).options(selectinload(Restaurant.schedules))))
    open_count = sum(1 for r in restaurants if availability(r.schedules, now).is_open)
    slot = meal_slot(now)
    return {
        "local_time": now.strftime("%H:%M"),
        "iso": now.isoformat(),
        "weekday": now.strftime("%A"),
        "slot": slot,
        "slot_label": SLOT_LABELS[slot],
        "open_restaurants": open_count,
        "total_restaurants": len(restaurants),
    }


@router.get("/discover/items")
def discover_items(
    q: str | None = Query(default=None, max_length=80),
    slot: Literal["breakfast", "lunch", "evening", "late_night", "now"] | None = None,
    cuisine: str | None = Query(default=None, max_length=40),
    diet: Literal["veg", "egg", "non_veg", "vegan", "jain"] | None = None,
    max_price: int | None = Query(default=None, ge=1, le=5000),
    open_now: bool = False,
    high_protein: bool = False,
    deals_only: bool = False,
    sort: SortKey = "match",
    at: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=60),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    now = resolve_now(at)
    roll_demo_inventory(db, now)
    target_slot = meal_slot(now) if slot == "now" else slot
    items = load_items(db)

    def keep(i: FoodItem) -> bool:
        if q:
            hay = f"{i.name} {i.description} {i.cuisine} {i.category} {i.restaurant.name} {' '.join(i.flavour_tags)}".lower()
            if not all(word in hay for word in q.lower().split()):
                return False
        if target_slot and target_slot not in i.meal_slots:
            return False
        if cuisine and i.cuisine != cuisine:
            return False
        if diet in ("veg", "egg", "non_veg") and i.diet != diet:
            return False
        if diet in ("vegan", "jain") and diet not in i.diet_tags:
            return False
        if high_protein and (not i.nutrition or i.nutrition.protein_g < 20):
            return False
        return True

    pool = [i for i in items if keep(i)]
    # Rank the filtered pool with the decision engine so every card carries a real match score.
    intent = CraveIntent(max_price=max_price, availability="open_now" if open_now else "any")
    # Discovery shows every dish that passes the student's hard constraints (diet, allergies,
    # dislikes, price, open-now), without the per-restaurant cap used for recommendations.
    result = rank(db, user, intent, now, limit=len(pool) or 1, candidates=pool, diversify=False) if pool else None
    ranked = result.items if result else []
    hidden = sum(v for k, v in (result.excluded if result else {}).items() if k in ("diet", "allergy", "dislike"))
    if deals_only:
        ranked = [r for r in ranked if r["deal"]]

    def key(r: dict):
        n = r.get("nutrition") or {}
        return {
            "match": (-r["match"]["score"],),
            "price_asc": (r["match"]["effective_price"],),
            "price_desc": (-r["match"]["effective_price"],),
            "prep_time": (r["prep_minutes"],),
            "protein": (-(n.get("protein_g") or 0),),
            "rating": (-(r["demo_rating"] or 0),),
        }[sort]

    ranked.sort(key=key)
    total = len(ranked)
    start = (page - 1) * page_size
    return {
        "items": ranked[start : start + page_size], "total": total, "page": page, "page_size": page_size,
        "hidden_by_food_dna": hidden, "data_source": swiggy_mcp.status(),
    }


@router.get("/items/{item_id}")
def item_detail(item_id: uuid.UUID, at: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    now = resolve_now(at)
    item = next((i for i in load_items(db) if i.id == item_id), None)
    if item is None:
        raise not_found("Dish")
    ranked = rank(db, user, CraveIntent(), now, limit=1, candidates=[item]).items
    if ranked:
        data = ranked[0]
    else:  # excluded by a hard constraint (e.g. allergy) - still viewable, clearly flagged
        data = serialize_item(item, item_availability(item, now), saved=item.id in saved_ids(db, user.id), deal=active_deals(db, now).get(item.id))
        data["constraint_warning"] = "This dish conflicts with your Food DNA (diet, allergy or dislikes)."
    r = item.restaurant
    av = availability(r.schedules, now)
    data["restaurant"].update({"description": r.description, "cuisines": r.cuisines, "image_url": r.image_url, "demo_rating": r.demo_rating, "status": av.label, "is_open": av.is_open})
    same = [i for i in load_items(db) if i.restaurant_id == r.id and i.id != item.id][:4]
    data["more_from_restaurant"] = [{"id": str(i.id), "name": i.name, "price": budget_engine.money(i.price), "image_url": i.image_url} for i in same]
    return {"item": data}


@router.get("/saved")
def list_saved(at: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    now = resolve_now(at)
    ids = saved_ids(db, user.id)
    pool = [i for i in load_items(db) if i.id in ids]
    deals = active_deals(db, now)
    return {"items": [serialize_item(i, item_availability(i, now), saved=True, deal=deals.get(i.id)) for i in pool]}


@router.post("/items/{item_id}/save", status_code=201)
def save_item(item_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if db.get(FoodItem, item_id) is None:
        raise not_found("Dish")
    try:
        db.add(SavedFoodItem(user_id=user.id, food_item_id=item_id))
        db.commit()
    except IntegrityError:
        db.rollback()  # already saved: idempotent
    return {"saved": True}


@router.delete("/items/{item_id}/save")
def unsave_item(item_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    removed = db.execute(
        delete(SavedFoodItem).where(SavedFoodItem.user_id == user.id, SavedFoodItem.food_item_id == item_id)
        .returning(SavedFoodItem.food_item_id)
    ).first()
    if removed:  # bulk deletes bypass the ORM capture hook, so emit here
        from app.events import EventType, emit

        emit(db, EventType.FOOD_UNSAVED, {"food_item_id": item_id, "source": "saved"}, user_id=user.id,
             entity_type="food_item", entity_id=item_id)
    db.commit()
    return {"saved": False}


@router.get("/dashboard")
def dashboard(at: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Home: student intelligence summary plus personalised collections. Everything is computed."""
    now = resolve_now(at)
    roll_demo_inventory(db, now)
    pocket = budget_engine.snapshot(db, user.id, now)
    top = rank(db, user, CraveIntent(), now, limit=8)
    deals = active_deals(db, now)
    discovered = db.scalar(select(func.count(func.distinct(Recommendation.food_item_id))).where(Recommendation.user_id == user.id)) or 0
    saved_count = db.scalar(select(func.count()).select_from(SavedFoodItem).where(SavedFoodItem.user_id == user.id)) or 0
    ctx = discover_context(at, db, user)
    avg_match = round(sum(i["match"]["percent"] for i in top.items[:5]) / max(1, len(top.items[:5]))) if top.items else 0

    def collection(intent: CraveIntent, limit: int = 8, **filters):
        pool = load_items(db)
        if filters.get("slot"):
            pool = [i for i in pool if filters["slot"] in i.meal_slots]
        if filters.get("protein"):
            pool = [i for i in pool if i.nutrition and i.nutrition.protein_g >= 20]
        if filters.get("deals"):
            pool = [i for i in pool if i.id in deals]
        return rank(db, user, intent, now, limit=limit, candidates=pool).items

    return {
        "context": ctx,
        "pocket": pocket.__dict__ | {"month": pocket.month.isoformat()},
        "stats": {
            "meals_discovered": int(discovered),
            "saved_count": int(saved_count),
            "personal_match": avg_match,
            "last_call_deals": len({d["listing_id"] for d in deals.values()}),
        },
        "top_picks": top.items,
        "collections": {
            # "Popular" = best demo rating among dishes that still fit the student (labelled demo in UI).
            "popular_near_campus": sorted(collection(CraveIntent(), limit=24), key=lambda i: -(i["demo_rating"] or 0))[:8],
            "late_night": collection(CraveIntent(), slot="late_night"),
            "under_100": collection(CraveIntent(max_price=100)),
            "under_150": collection(CraveIntent(max_price=150)),
            "high_protein": collection(CraveIntent(nutrition_priority="high_protein"), protein=True),
            "last_call": collection(CraveIntent(), deals=True),
        },
        "data_source": swiggy_mcp.status(),
    }
