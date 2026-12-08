"""Razorpay Standard Checkout, TEST MODE ONLY.

Flow (per Razorpay's integration steps): create an order on the server with the Orders API, open
Checkout in the browser with that order_id, then verify the returned signature on the server before
fulfilling. Webhooks are a backup confirmation for payments whose browser tab closed early.

FoodVerse sells demo listings, so `Settings.payments_enabled` refuses live keys: no real money can
be taken. Keys come only from environment variables; the key secret never reaches the browser.
"""

import hashlib
import hmac
import logging

import httpx

from app.core.config import get_settings
from app.core.errors import AppError

log = logging.getLogger("foodverse.razorpay")

ORDERS_URL = "https://api.razorpay.com/v1/orders"
CHECKOUT_NAME = "FoodVerse (concept demo)"


def enabled() -> bool:
    return get_settings().payments_enabled


def status() -> dict:
    s = get_settings()
    if s.razorpay_key_id and s.razorpay_key_id.startswith("rzp_live_"):
        log.error("Live Razorpay keys are configured; payments stay off. FoodVerse runs in test mode only.")
    return {"enabled": s.payments_enabled, "mode": "test" if s.payments_enabled else "off"}


def create_order(amount_paise: int, receipt: str, notes: dict[str, str]) -> str:
    """Create a Razorpay order and return its id. Amount is in paise."""
    s = get_settings()
    try:
        r = httpx.post(
            ORDERS_URL,
            auth=(s.razorpay_key_id or "", s.razorpay_key_secret or ""),
            json={"amount": amount_paise, "currency": "INR", "receipt": receipt[:40], "notes": notes},
            timeout=10.0,
        )
    except httpx.HTTPError as exc:
        log.warning("Razorpay order request failed (%s)", type(exc).__name__)
        raise AppError(502, "payment_unavailable", "Payments are unavailable right now. Please try again.") from exc
    if not r.is_success:
        log.warning("Razorpay order creation failed: HTTP %s", r.status_code)
        raise AppError(502, "payment_unavailable", "Payments are unavailable right now. Please try again.")
    order = r.json()
    if order.get("amount") != amount_paise or not str(order.get("id", "")).startswith("order_"):
        raise AppError(502, "payment_unavailable", "Payments are unavailable right now. Please try again.")
    return order["id"]


def _hmac_hex(secret: str, message: bytes) -> str:
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def verify_payment_signature(order_id: str, payment_id: str, signature: str) -> bool:
    """Razorpay: signature = HMAC-SHA256(order_id + "|" + payment_id, key_secret), hex."""
    secret = get_settings().razorpay_key_secret
    if not secret:
        return False
    expected = _hmac_hex(secret, f"{order_id}|{payment_id}".encode())
    return hmac.compare_digest(expected, signature or "")


def verify_webhook_signature(raw_body: bytes, signature: str | None) -> bool:
    """X-Razorpay-Signature = HMAC-SHA256(raw request body, webhook secret), hex."""
    secret = get_settings().razorpay_webhook_secret
    if not secret or not signature:
        return False
    return hmac.compare_digest(_hmac_hex(secret, raw_body), signature)
