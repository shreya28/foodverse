"""Swiggy Experience: food experiences and group dining, with a demo booking flow."""

import secrets
import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.errors import AppError, not_found
from app.core.security import current_user
from app.integrations import razorpay
from app.models import Expense, Experience, ExperienceBooking, User
from app.services import payments
from app.services.availability_engine import resolve_now, tz
from app.services.budget_engine import money

router = APIRouter(prefix="/api/experiences", tags=["experiences"])

Kind = Literal["group_dining", "birthday", "food_trail", "cuisine_discovery", "outing"]


class BookIn(BaseModel):
    group_size: int = Field(ge=1, le=30)
    booking_date: date
    time_slot: str = Field(min_length=3, max_length=20)
    occasion: str | None = Field(default=None, max_length=40)
    notes: str = Field(default="", max_length=300)
    log_expense: bool = False


def exp_payload(e: Experience, group_size: int | None = None, budget_pp: int | None = None) -> dict:
    data = {
        "id": str(e.id), "slug": e.slug, "title": e.title, "kind": e.kind, "occasions": e.occasions, "cuisine": e.cuisine,
        "summary": e.summary, "description": e.description, "highlights": e.highlights, "image_url": e.image_url,
        "venue_name": e.venue_name, "area": e.area, "price_per_person": money(e.price_per_person),
        "min_group": e.min_group, "max_group": e.max_group, "duration_minutes": e.duration_minutes,
        "time_slots": e.time_slots, "demo_rating": e.demo_rating, "is_demo": e.is_demo,
    }
    if group_size:
        data["estimated_total"] = money(Decimal(e.price_per_person) * group_size)
    # A simple, explainable fit score for the filters the student chose
    fit = 1.0
    if budget_pp:
        fit -= max(0.0, (float(e.price_per_person) - budget_pp) / budget_pp)
    data["fit"] = round(max(0.0, fit) * 100)
    return data


def booking_payload(b: ExperienceBooking) -> dict:
    return {
        "id": str(b.id), "reference": b.reference, "status": b.status, "group_size": b.group_size,
        "booking_date": b.booking_date.isoformat(), "time_slot": b.time_slot, "occasion": b.occasion, "notes": b.notes,
        "price_per_person": money(b.price_per_person), "total": money(Decimal(b.price_per_person) * b.group_size),
        "created_at": b.created_at.astimezone(tz()).isoformat(),
        "experience": {"id": str(b.experience.id), "slug": b.experience.slug, "title": b.experience.title, "image_url": b.experience.image_url, "venue_name": b.experience.venue_name, "area": b.experience.area},
        "is_demo": b.experience.is_demo,
    }


@router.get("")
def list_experiences(
    kind: Kind | None = None,
    occasion: str | None = Query(default=None, max_length=40),
    cuisine: str | None = Query(default=None, max_length=40),
    group_size: int | None = Query(default=None, ge=1, le=30),
    budget_pp: int | None = Query(default=None, ge=50, le=20000),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    items = list(db.scalars(select(Experience)))
    if kind:
        items = [e for e in items if e.kind == kind]
    if occasion:
        items = [e for e in items if occasion in e.occasions]
    if cuisine:
        items = [e for e in items if e.cuisine == cuisine]
    if group_size:
        items = [e for e in items if e.min_group <= group_size <= e.max_group]
    if budget_pp:
        items = [e for e in items if float(e.price_per_person) <= budget_pp]
    payload = [exp_payload(e, group_size, budget_pp) for e in items]
    payload.sort(key=lambda d: (-(d["demo_rating"] or 0), d["price_per_person"]))
    return {"experiences": payload, "total": len(payload)}


@router.get("/bookings")
def my_bookings(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(ExperienceBooking).where(ExperienceBooking.user_id == user.id, ExperienceBooking.status != "pending_payment").options(selectinload(ExperienceBooking.experience)).order_by(ExperienceBooking.booking_date.desc()))
    return {"bookings": [booking_payload(b) for b in rows]}


@router.post("/bookings/{bid}/cancel")
def cancel_booking(bid: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    b = db.scalar(select(ExperienceBooking).where(ExperienceBooking.id == bid, ExperienceBooking.user_id == user.id).options(selectinload(ExperienceBooking.experience)))
    if b is None:
        raise not_found("Booking")
    if b.status != "confirmed":
        raise AppError(409, "not_cancellable", "This booking is already cancelled.")
    b.status = "cancelled"
    db.execute(delete(Expense).where(Expense.user_id == user.id, Expense.source_ref == b.id))
    db.commit()
    return {"booking": booking_payload(b), "refund_note": payments.REFUND_NOTE if payments.was_paid(db, b.id) else None}


@router.get("/{slug}")
def get_experience(slug: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    e = db.scalar(select(Experience).where(Experience.slug == slug))
    if e is None:
        raise not_found("Experience")
    return {"experience": exp_payload(e)}


@router.post("/{eid}/book", status_code=201)
def book(eid: uuid.UUID, body: BookIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    e = db.get(Experience, eid)
    if e is None:
        raise not_found("Experience")
    today = resolve_now().date()
    if body.booking_date < today or body.booking_date > today + timedelta(days=60):
        raise AppError(422, "validation_error", "Choose a date between today and the next 60 days.")
    if not e.min_group <= body.group_size <= e.max_group:
        raise AppError(422, "validation_error", f"This experience is for groups of {e.min_group} to {e.max_group}.")
    if body.time_slot not in e.time_slots:
        raise AppError(422, "validation_error", "Pick one of the listed time slots.")
    b = ExperienceBooking(
        experience_id=e.id, user_id=user.id, group_size=body.group_size, booking_date=body.booking_date,
        time_slot=body.time_slot, occasion=body.occasion, notes=body.notes.strip(), price_per_person=e.price_per_person,
        reference=f"FV-{secrets.token_hex(3).upper()}", status="pending_payment" if razorpay.enabled() else "confirmed",
    )
    db.add(b)
    db.flush()
    checkout = None
    if razorpay.enabled():
        # The organiser pays for the whole group; Pocket still logs only their share, once paid.
        checkout = payments.start(db, user, "experience_booking", b.id, Decimal(e.price_per_person) * body.group_size, e.title, body.log_expense)
    elif body.log_expense:
        # Students usually split group plans, so Pocket logs this student's share only.
        db.add(Expense(user_id=user.id, amount=Decimal(e.price_per_person), category="experiences", note=f"{e.title} (your share, demo)", spent_at=resolve_now(), source="experience", source_ref=b.id))
    db.commit()
    b = db.scalar(select(ExperienceBooking).where(ExperienceBooking.id == b.id).options(selectinload(ExperienceBooking.experience)))
    return {"booking": booking_payload(b), "payment": checkout}
