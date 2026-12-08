"""Payment lifecycle for bookings and reservations (Razorpay test mode).

pending_payment --(signature verified or webhook)--> confirmed / reserved
pending_payment --(checkout dismissed)------------> cancelled

Fulfilment is idempotent: the browser's verify call and the webhook may both arrive.
"""

import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations import razorpay
from app.models import Expense, ExperienceBooking, Payment, SurplusListing, SurplusReservation, User
from app.services.availability_engine import resolve_now

Purpose = Literal["experience_booking", "last_call_reservation"]
Outcome = Literal["confirmed", "needs_refund", "cancelled"]


def to_paise(amount: Decimal) -> int:
    return int((Decimal(amount) * 100).quantize(Decimal("1")))


def start(db: Session, user: User, purpose: Purpose, ref_id: uuid.UUID, amount: Decimal, description: str, log_expense: bool) -> dict:
    """Create the Razorpay order and our Payment row; return what Checkout needs."""
    paise = to_paise(amount)
    order_id = razorpay.create_order(paise, f"fv-{purpose[:4]}-{ref_id.hex[:24]}", {"purpose": purpose, "ref": str(ref_id)})
    db.add(Payment(user_id=user.id, purpose=purpose, ref_id=ref_id, amount_paise=paise, log_expense=log_expense, razorpay_order_id=order_id))
    return {
        "provider": "razorpay",
        "mode": "test",
        "key_id": get_settings().razorpay_key_id,
        "order_id": order_id,
        "amount": paise,
        "currency": "INR",
        "name": razorpay.CHECKOUT_NAME,
        "description": f"{description} (test payment, no real money)",
    }


def hold_cutoff():
    return func.now() - timedelta(minutes=get_settings().payment_hold_minutes)


def _fulfil_booking(db: Session, p: Payment) -> Outcome:
    b = db.scalar(select(ExperienceBooking).where(ExperienceBooking.id == p.ref_id).with_for_update())
    if b is None or b.status == "cancelled":
        return "needs_refund"
    if b.status == "pending_payment":
        b.status = "confirmed"
        if p.log_expense:
            # Students usually split group plans, so Pocket logs this student's share only.
            db.add(Expense(user_id=p.user_id, amount=Decimal(b.price_per_person), category="experiences", note=f"{b.experience.title} (your share, demo)", spent_at=resolve_now(), source="experience", source_ref=b.id))
    return "confirmed"


def _fulfil_reservation(db: Session, p: Payment) -> Outcome:
    r = db.scalar(select(SurplusReservation).where(SurplusReservation.id == p.ref_id).with_for_update())
    if r is None or r.status == "cancelled":
        return "needs_refund"
    if r.status == "pending_payment":
        listing = db.scalar(select(SurplusListing).where(SurplusListing.id == r.listing_id).with_for_update())
        expired = db.scalar(select(SurplusReservation.created_at < hold_cutoff()).where(SurplusReservation.id == r.id))
        if expired:
            # The hold lapsed, so others may have taken the stock meanwhile: check again.
            from app.services.catalogue import reserved_quantities

            taken = reserved_quantities(db, [listing.id]).get(listing.id, 0)
            if taken + r.quantity > listing.quantity_total:
                r.status = "cancelled"
                return "needs_refund"
        r.status = "reserved"
        if p.log_expense:
            db.add(Expense(user_id=p.user_id, amount=Decimal(r.unit_price) * r.quantity, category="last_call", note=f"{listing.title} (Last Call, demo)", spent_at=resolve_now(), source="last_call", food_item_id=listing.food_item_id, source_ref=r.id))
    return "confirmed"


def fulfil(db: Session, order_id: str, payment_id: str, user_id: uuid.UUID | None = None) -> tuple[Payment | None, Outcome | None]:
    """Mark an order paid and confirm what it pays for. Safe to call more than once."""
    q = select(Payment).where(Payment.razorpay_order_id == order_id).with_for_update()
    if user_id is not None:
        q = q.where(Payment.user_id == user_id)
    p = db.scalar(q)
    if p is None:
        return None, None
    if p.status != "paid":
        p.status = "paid"
        p.razorpay_payment_id = payment_id
    outcome = _fulfil_booking(db, p) if p.purpose == "experience_booking" else _fulfil_reservation(db, p)
    db.commit()
    return p, outcome


def abandon(db: Session, order_id: str, user_id: uuid.UUID) -> Payment | None:
    """Checkout closed without paying: release the pending booking or reservation."""
    p = db.scalar(select(Payment).where(Payment.razorpay_order_id == order_id, Payment.user_id == user_id).with_for_update())
    if p is None:
        return None
    if p.status == "created":
        p.status = "cancelled"
        model = ExperienceBooking if p.purpose == "experience_booking" else SurplusReservation
        target = db.scalar(select(model).where(model.id == p.ref_id).with_for_update())
        if target is not None and target.status == "pending_payment":
            target.status = "cancelled"
        db.commit()
    return p


def was_paid(db: Session, ref_id: uuid.UUID) -> bool:
    return db.scalar(select(func.count()).select_from(Payment).where(Payment.ref_id == ref_id, Payment.status == "paid")) > 0


REFUND_NOTE = "This was a Razorpay test payment, so no real money moved and nothing needs refunding."
