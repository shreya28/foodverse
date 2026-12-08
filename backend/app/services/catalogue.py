"""Shared catalogue reads: items with restaurant, schedule, nutrition and live Last Call deals."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    FoodItem,
    Restaurant,
    SavedFoodItem,
    SurplusListing,
    SurplusReservation,
)
from app.services.availability_engine import Availability, availability, resolve_now
from app.services.budget_engine import money


def load_items(db: Session) -> list[FoodItem]:
    return list(
        db.scalars(
            select(FoodItem).options(
                selectinload(FoodItem.restaurant).selectinload(Restaurant.schedules),
                selectinload(FoodItem.nutrition),
            )
        )
    )


def active_reservation():
    """Reservations that hold stock: paid/confirmed ones, plus unpaid ones still inside the payment hold."""
    from app.services.payments import hold_cutoff

    return or_(
        SurplusReservation.status.in_(("reserved", "collected")),
        and_(SurplusReservation.status == "pending_payment", SurplusReservation.created_at >= hold_cutoff()),
    )


def reserved_quantities(db: Session, listing_ids: list[uuid.UUID] | None = None) -> dict[uuid.UUID, int]:
    q = (
        select(SurplusReservation.listing_id, func.coalesce(func.sum(SurplusReservation.quantity), 0))
        .where(active_reservation())
        .group_by(SurplusReservation.listing_id)
    )
    if listing_ids is not None:
        q = q.where(SurplusReservation.listing_id.in_(listing_ids))
    return {lid: int(n) for lid, n in db.execute(q).all()}


def roll_demo_inventory(db: Session, _ignored: datetime | None = None) -> int:
    """Demo mode only: restock expired *simulated* listings around the real current time.

    Uses the real clock on purpose: the demo time-simulator must never change stored data.
    Real partner listings (is_demo = false) are never touched.
    """
    now = resolve_now()
    expired = list(db.scalars(select(SurplusListing).where(SurplusListing.is_demo.is_(True), SurplusListing.collect_until <= now)))
    for n, listing in enumerate(expired):
        window = listing.collect_until - listing.collect_from
        listing.collect_from = now - timedelta(minutes=15 + 10 * (n % 4))
        listing.collect_until = listing.collect_from + window
        listing.best_before = listing.collect_until + timedelta(hours=2)
        # Old demo reservations for the previous window no longer hold stock.
        for r in db.scalars(select(SurplusReservation).where(SurplusReservation.listing_id == listing.id, SurplusReservation.status == "reserved")):
            r.status = "collected"
    if expired:
        db.commit()
    return len(expired)


def active_deals(db: Session, _simulated: datetime | None = None) -> dict[uuid.UUID, dict]:
    """Food item id -> best active Last Call deal with stock left (always judged on the real clock)."""
    now = resolve_now()
    listings = list(
        db.scalars(
            select(SurplusListing).where(
                SurplusListing.status == "active",
                SurplusListing.food_item_id.is_not(None),
                SurplusListing.collect_until > now,
            )
        )
    )
    reserved = reserved_quantities(db, [l.id for l in listings])
    deals: dict[uuid.UUID, dict] = {}
    for l in listings:
        left = l.quantity_total - reserved.get(l.id, 0)
        if left <= 0:
            continue
        current = deals.get(l.food_item_id)  # type: ignore[arg-type]
        if current is None or float(l.discounted_price) < current["price"]:
            deals[l.food_item_id] = {  # type: ignore[index]
                "listing_id": str(l.id),
                "price": money(l.discounted_price),
                "original_price": money(l.original_price),
                "discount_pct": round((1 - float(l.discounted_price) / float(l.original_price)) * 100),
                "remaining": left,
                "collect_until": l.collect_until.isoformat(),
                "is_open_for_pickup": l.collect_from <= now,
            }
    return deals


def saved_ids(db: Session, user_id: uuid.UUID) -> set[uuid.UUID]:
    return set(db.scalars(select(SavedFoodItem.food_item_id).where(SavedFoodItem.user_id == user_id)))


def nutrition_dict(item: FoodItem) -> dict | None:
    n = item.nutrition
    if n is None:
        return None
    return {
        "serving": n.serving,
        "calories": n.calories,
        "protein_g": n.protein_g,
        "carbs_g": n.carbs_g,
        "fat_g": n.fat_g,
        "fibre_g": n.fibre_g,
        "ingredients": n.ingredients,
        "allergens": n.allergens,
        "source_type": n.source_type,
        "source_note": n.source_note,
    }


def serialize_item(
    item: FoodItem,
    av: Availability,
    *,
    saved: bool = False,
    deal: dict | None = None,
    match: dict | None = None,
    include_nutrition: bool = True,
) -> dict:
    r = item.restaurant
    return {
        "id": str(item.id),
        "slug": item.slug,
        "name": item.name,
        "description": item.description,
        "cuisine": item.cuisine,
        "category": item.category,
        "price": money(item.price),
        "image_url": item.image_url,
        "diet": item.diet,
        "diet_tags": item.diet_tags,
        "flavour_tags": item.flavour_tags,
        "spice_level": item.spice_level,
        "prep_minutes": item.prep_minutes,
        "meal_slots": item.meal_slots,
        "demo_rating": item.demo_rating,
        "is_demo": item.is_demo,
        "restaurant": {
            "id": str(r.id),
            "name": r.name,
            "slug": r.slug,
            "area": r.area,
            "distance_km": r.distance_km,
        },
        "availability": {
            "is_open": av.is_open,
            "label": av.label,
            "closes_at": av.closes_at,
            "opens_at": av.opens_at,
            "source": "demo_schedule" if r.is_demo else "partner_schedule",
        },
        "saved": saved,
        "deal": deal,
        "match": match,
        "nutrition": nutrition_dict(item) if include_nutrition else None,
    }


def item_availability(item: FoodItem, now: datetime) -> Availability:
    return availability(item.restaurant.schedules, now)
