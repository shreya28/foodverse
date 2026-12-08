"""Swiggy Last Call: discounted surplus food. All inventory is simulated until partners exist."""

import secrets
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.errors import AppError, not_found
from app.core.security import current_user
from app.integrations import razorpay
from app.models import Expense, SurplusListing, SurplusReservation, User
from app.services.budget_engine import money
from app.services.availability_engine import resolve_now, tz
from app.services import payments
from app.services.catalogue import active_reservation, reserved_quantities, roll_demo_inventory

router = APIRouter(prefix="/api/last-call", tags=["last-call"])

MAX_ACTIVE_PER_LISTING = 3


class ReserveIn(BaseModel):
    quantity: int = Field(default=1, ge=1, le=3)
    log_expense: bool = False


def listing_payload(l: SurplusListing, reserved: int, now) -> dict:
    remaining = max(0, l.quantity_total - reserved)
    if l.status != "active":
        state = l.status
    elif l.collect_until <= now:
        state = "expired"
    elif remaining == 0:
        state = "sold_out"
    elif l.collect_from > now:
        state = "upcoming"
    else:
        state = "collecting"
    return {
        "id": str(l.id),
        "title": l.title,
        "description": l.description,
        "image_url": l.image_url,
        "original_price": money(l.original_price),
        "discounted_price": money(l.discounted_price),
        "discount_pct": round((1 - float(l.discounted_price) / float(l.original_price)) * 100),
        "quantity_total": l.quantity_total,
        "remaining": remaining,
        "collect_from": l.collect_from.astimezone(tz()).isoformat(),
        "collect_until": l.collect_until.astimezone(tz()).isoformat(),
        "best_before": l.best_before.astimezone(tz()).isoformat(),
        "diet": l.diet,
        "diet_tags": l.diet_tags,
        "state": state,
        "is_demo": l.is_demo,
        "food_item_id": str(l.food_item_id) if l.food_item_id else None,
        "restaurant": {"id": str(l.restaurant.id), "name": l.restaurant.name, "area": l.restaurant.area, "distance_km": l.restaurant.distance_km},
    }


def reservation_payload(r: SurplusReservation, now) -> dict:
    l = r.listing
    return {
        "id": str(r.id),
        "quantity": r.quantity,
        "unit_price": money(r.unit_price),
        "total": money(Decimal(r.unit_price) * r.quantity),
        "savings": money((Decimal(l.original_price) - Decimal(r.unit_price)) * r.quantity),
        "pickup_code": r.pickup_code,
        "status": r.status,
        "created_at": r.created_at.astimezone(tz()).isoformat(),
        "listing": {"id": str(l.id), "title": l.title, "image_url": l.image_url, "restaurant": l.restaurant.name, "area": l.restaurant.area, "collect_from": l.collect_from.astimezone(tz()).isoformat(), "collect_until": l.collect_until.astimezone(tz()).isoformat()},
        "is_demo": l.is_demo,
    }


@router.get("/listings")
def list_listings(
    diet: str | None = Query(default=None, pattern="^(veg|egg|non_veg)$"),
    sort: str = Query(default="ending_soon", pattern="^(ending_soon|biggest_discount|lowest_price)$"),
    include_closed: bool = False,
    at: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    now = resolve_now(at)
    roll_demo_inventory(db, now)
    q = select(SurplusListing).options(selectinload(SurplusListing.restaurant))
    if diet:
        q = q.where(SurplusListing.diet == diet)
    listings = list(db.scalars(q))
    reserved = reserved_quantities(db)
    out = [listing_payload(l, reserved.get(l.id, 0), now) for l in listings]
    if not include_closed:
        out = [o for o in out if o["state"] in ("collecting", "upcoming", "sold_out")]
    keyfn = {
        "ending_soon": lambda o: (o["state"] == "sold_out", o["collect_until"]),
        "biggest_discount": lambda o: (o["state"] == "sold_out", -o["discount_pct"]),
        "lowest_price": lambda o: (o["state"] == "sold_out", o["discounted_price"]),
    }[sort]
    out.sort(key=keyfn)
    total_savings = sum((o["original_price"] - o["discounted_price"]) * o["remaining"] for o in out if o["state"] != "sold_out")
    return {"listings": out, "server_time": now.isoformat(), "potential_savings": round(total_savings), "is_simulated": True}


@router.get("/listings/{lid}")
def get_listing(lid: uuid.UUID, at: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    now = resolve_now(at)
    l = db.scalar(select(SurplusListing).where(SurplusListing.id == lid).options(selectinload(SurplusListing.restaurant), selectinload(SurplusListing.food_item)))
    if l is None:
        raise not_found("Listing")
    data = listing_payload(l, reserved_quantities(db, [l.id]).get(l.id, 0), now)
    if l.food_item and l.food_item.nutrition:
        n = l.food_item.nutrition
        data["nutrition"] = {"calories": n.calories, "protein_g": n.protein_g, "allergens": n.allergens, "source_type": n.source_type}
    mine = db.scalar(select(func.coalesce(func.sum(SurplusReservation.quantity), 0)).where(SurplusReservation.listing_id == l.id, SurplusReservation.user_id == user.id, SurplusReservation.status == "reserved"))
    data["my_reserved"] = int(mine or 0)
    return {"listing": data}


@router.post("/listings/{lid}/reserve", status_code=201)
def reserve(lid: uuid.UUID, body: ReserveIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    now = resolve_now()
    # Lock the listing row so two students cannot both take the last portion.
    l = db.scalar(select(SurplusListing).where(SurplusListing.id == lid).with_for_update())
    if l is None:
        raise not_found("Listing")
    reserved = reserved_quantities(db, [l.id]).get(l.id, 0)
    state = listing_payload(l, reserved, now)["state"]
    if state in ("expired", "withdrawn", "paused"):
        raise AppError(409, "listing_closed", "This deal is no longer available.")
    if state == "sold_out" or reserved + body.quantity > l.quantity_total:
        raise AppError(409, "insufficient_quantity", f"Only {max(0, l.quantity_total - reserved)} left. Try a smaller quantity.")
    mine = db.scalar(select(func.coalesce(func.sum(SurplusReservation.quantity), 0)).where(SurplusReservation.listing_id == l.id, SurplusReservation.user_id == user.id, active_reservation())) or 0
    if mine + body.quantity > MAX_ACTIVE_PER_LISTING:
        raise AppError(409, "limit_reached", f"You can hold up to {MAX_ACTIVE_PER_LISTING} portions of one deal, so more students get a share.")
    pay = razorpay.enabled()
    r = SurplusReservation(
        listing_id=l.id, user_id=user.id, quantity=body.quantity, unit_price=l.discounted_price,
        pickup_code=f"LC-{secrets.randbelow(9000) + 1000}", status="pending_payment" if pay else "reserved",
    )
    db.add(r)
    db.flush()
    checkout = None
    if pay:
        # Stock is held for a few minutes while the student pays; Pocket logs the spend once paid.
        checkout = payments.start(db, user, "last_call_reservation", r.id, Decimal(l.discounted_price) * body.quantity, f"Last Call: {l.title}", body.log_expense)
    elif body.log_expense:
        db.add(Expense(user_id=user.id, amount=Decimal(l.discounted_price) * body.quantity, category="last_call", note=f"{l.title} (Last Call, demo)", spent_at=now, source="last_call", food_item_id=l.food_item_id, source_ref=r.id))
    db.commit()
    db.refresh(r)
    r = db.scalar(select(SurplusReservation).where(SurplusReservation.id == r.id).options(selectinload(SurplusReservation.listing).selectinload(SurplusListing.restaurant)))
    return {"reservation": reservation_payload(r, now), "payment": checkout}


@router.get("/reservations")
def my_reservations(db: Session = Depends(get_db), user: User = Depends(current_user)):
    now = resolve_now()
    rows = db.scalars(
        select(SurplusReservation).where(SurplusReservation.user_id == user.id, SurplusReservation.status != "pending_payment")
        .options(selectinload(SurplusReservation.listing).selectinload(SurplusListing.restaurant))
        .order_by(SurplusReservation.created_at.desc())
    )
    return {"reservations": [reservation_payload(r, now) for r in rows]}


@router.post("/reservations/{rid}/cancel")
def cancel(rid: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    r = db.scalar(select(SurplusReservation).where(SurplusReservation.id == rid, SurplusReservation.user_id == user.id).options(selectinload(SurplusReservation.listing).selectinload(SurplusListing.restaurant)))
    if r is None:
        raise not_found("Reservation")
    if r.status != "reserved":
        raise AppError(409, "not_cancellable", "Only active reservations can be cancelled.")
    r.status = "cancelled"
    # Undo the matching Pocket spend, if it was logged.
    db.execute(delete(Expense).where(Expense.user_id == user.id, Expense.source_ref == r.id))
    db.commit()
    return {"reservation": reservation_payload(r, resolve_now()), "refund_note": payments.REFUND_NOTE if payments.was_paid(db, r.id) else None}
