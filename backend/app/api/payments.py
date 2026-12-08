"""Razorpay (test mode) payment confirmation endpoints."""

import json
import logging

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError, not_found
from app.core.security import current_user
from app.integrations import razorpay
from app.models import User
from app.services import payments

log = logging.getLogger("foodverse.payments")

router = APIRouter(prefix="/api/payments", tags=["payments"])

WEBHOOK_PATH = "/api/payments/webhook"

MESSAGES = {
    "confirmed": "Payment verified. You're confirmed.",
    "needs_refund": "Your test payment went through, but this was released before it completed (the deal may have "
    "sold out). " + payments.REFUND_NOTE,
}


class VerifyIn(BaseModel):
    razorpay_order_id: str = Field(min_length=6, max_length=40)
    razorpay_payment_id: str = Field(min_length=6, max_length=40)
    razorpay_signature: str = Field(min_length=16, max_length=128)


@router.post("/verify")
def verify(body: VerifyIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not razorpay.enabled():
        raise AppError(409, "payments_disabled", "Payments are not switched on.")
    # Mandatory server-side check: never confirm on the browser's word alone.
    if not razorpay.verify_payment_signature(body.razorpay_order_id, body.razorpay_payment_id, body.razorpay_signature):
        log.warning("Rejected a payment with an invalid signature")
        raise AppError(400, "payment_verification_failed", "We couldn't verify this payment, so nothing was confirmed.")
    p, outcome = payments.fulfil(db, body.razorpay_order_id, body.razorpay_payment_id, user_id=user.id)
    if p is None:
        raise not_found("Payment")
    return {"status": outcome, "purpose": p.purpose, "ref_id": str(p.ref_id), "message": MESSAGES[outcome]}


@router.post("/{order_id}/cancel")
def cancel(order_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    p = payments.abandon(db, order_id[:40], user.id)
    if p is None:
        raise not_found("Payment")
    return {"status": p.status}


@router.post("/webhook", include_in_schema=False)
async def webhook(request: Request, db: Session = Depends(get_db)):
    """Backup confirmation from Razorpay (payment.captured / order.paid). Authenticated by HMAC, not cookies."""
    raw = await request.body()
    if not razorpay.verify_webhook_signature(raw, request.headers.get("x-razorpay-signature")):
        raise AppError(400, "bad_signature", "Invalid webhook signature.")
    try:
        event = json.loads(raw)
        entity = event["payload"]["payment"]["entity"]
        order_id, payment_id = entity["order_id"], entity["id"]
    except (ValueError, KeyError, TypeError):
        return {"ok": True, "ignored": True}
    if event.get("event") in ("payment.captured", "order.paid") and order_id:
        payments.fulfil(db, order_id, payment_id)
    return {"ok": True}
