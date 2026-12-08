"""Razorpay test-mode payments for experience bookings and Last Call reservations (API mocked)."""

import hashlib
import hmac
import itertools
import json
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.core import database
from app.core.config import get_settings
from app.integrations import razorpay
from app.services import payments

KEY_ID, SECRET, WEBHOOK_SECRET = "rzp_test_FoodVerseDemo", "test-secret-not-real", "webhook-secret-not-real"
_ids = itertools.count(1)


def _sig(secret: str, msg: str | bytes) -> str:
    return hmac.new(secret.encode(), msg if isinstance(msg, bytes) else msg.encode(), hashlib.sha256).hexdigest()


@pytest.fixture
def pay_on(monkeypatch):
    s = get_settings().model_copy(update={"razorpay_key_id": KEY_ID, "razorpay_key_secret": SECRET, "razorpay_webhook_secret": WEBHOOK_SECRET})
    monkeypatch.setattr(razorpay, "get_settings", lambda: s)
    monkeypatch.setattr(payments, "get_settings", lambda: s)
    orders: list[tuple[int, str]] = []

    def fake_order(amount_paise, receipt, notes):
        order_id = f"order_T{next(_ids):08d}"
        orders.append((amount_paise, order_id))
        return order_id

    monkeypatch.setattr(razorpay, "create_order", fake_order)
    return orders


def _verify(client, checkout, valid=True):
    pid = f"pay_T{next(_ids):08d}"
    sig = _sig(SECRET, f"{checkout['order_id']}|{pid}") if valid else "0" * 64
    return client.post("/api/payments/verify", json={"razorpay_order_id": checkout["order_id"], "razorpay_payment_id": pid, "razorpay_signature": sig})


def _book(client, log_expense=True):
    e = client.get("/api/experiences").json()["experiences"][0]
    body = {"group_size": max(e["min_group"], 2), "booking_date": (date.today() + timedelta(days=5)).isoformat(), "time_slot": e["time_slots"][0], "log_expense": log_expense}
    r = client.post(f"/api/experiences/{e['id']}/book", json=body)
    assert r.status_code == 201, r.text
    return e, body, r.json()


def _open_listing(client):
    listings = client.get("/api/last-call/listings").json()["listings"]
    return next(l for l in listings if l["state"] == "collecting" and l["remaining"] >= 2)


def _spent(client):
    return client.get("/api/pocket/summary").json()["snapshot"]["spent_month"]


def test_live_keys_are_refused():
    s = get_settings()
    assert not s.model_copy(update={"razorpay_key_id": "rzp_live_x", "razorpay_key_secret": "x"}).payments_enabled
    assert s.model_copy(update={"razorpay_key_id": "rzp_test_x", "razorpay_key_secret": "x"}).payments_enabled
    assert not s.model_copy(update={"razorpay_key_id": "rzp_test_x", "razorpay_key_secret": None}).payments_enabled


def test_without_keys_booking_confirms_instantly(client):
    _, _, data = _book(client)
    assert data["booking"]["status"] == "confirmed" and data["payment"] is None


def test_booking_paid_then_confirmed(client, pay_on):
    e, body, data = _book(client)
    checkout = data["payment"]
    assert data["booking"]["status"] == "pending_payment"
    assert checkout["key_id"] == KEY_ID and checkout["mode"] == "test" and "no real money" in checkout["description"]
    assert checkout["amount"] == round(e["price_per_person"] * body["group_size"] * 100)
    assert "secret" not in json.dumps(checkout).lower()
    # Not a booking (and no Pocket spend) until the payment is verified
    assert client.get("/api/experiences/bookings").json()["bookings"] == []
    assert _spent(client) == 0

    r = _verify(client, checkout)
    assert r.status_code == 200 and r.json()["status"] == "confirmed"
    bookings = client.get("/api/experiences/bookings").json()["bookings"]
    assert [b["status"] for b in bookings] == ["confirmed"]
    assert _spent(client) == e["price_per_person"], "Pocket logs the student's share once paid"

    # The verify call and the webhook may both arrive: no double spend
    assert _verify(client, checkout).status_code == 200
    assert _spent(client) == e["price_per_person"]

    cancel = client.post(f"/api/experiences/bookings/{bookings[0]['id']}/cancel").json()
    assert "test payment" in cancel["refund_note"]


def test_bad_signature_confirms_nothing(client, pay_on):
    _, _, data = _book(client)
    r = _verify(client, data["payment"], valid=False)
    assert r.status_code == 400 and r.json()["error"]["code"] == "payment_verification_failed"
    assert client.get("/api/experiences/bookings").json()["bookings"] == []


def test_other_students_cannot_verify_your_order(client, anon, pay_on):
    from tests.conftest import register

    _, _, data = _book(client)
    register(anon)
    assert _verify(anon, data["payment"]).status_code == 404


def test_reservation_holds_stock_and_dismiss_releases_it(client, pay_on):
    l = _open_listing(client)
    data = client.post(f"/api/last-call/listings/{l['id']}/reserve", json={"quantity": 2}).json()
    assert data["reservation"]["status"] == "pending_payment"
    assert data["payment"]["amount"] == round(l["discounted_price"] * 2 * 100)
    held = client.get(f"/api/last-call/listings/{l['id']}").json()["listing"]["remaining"]
    assert held == l["remaining"] - 2, "an unpaid checkout holds the portions"

    assert client.post(f"/api/payments/{data['payment']['order_id']}/cancel").json()["status"] == "cancelled"
    assert client.get(f"/api/last-call/listings/{l['id']}").json()["listing"]["remaining"] == l["remaining"]


def test_paid_reservation_gets_pickup_code(client, pay_on):
    l = _open_listing(client)
    data = client.post(f"/api/last-call/listings/{l['id']}/reserve", json={"quantity": 1, "log_expense": True}).json()
    assert _verify(client, data["payment"]).json()["status"] == "confirmed"
    mine = client.get("/api/last-call/reservations").json()["reservations"]
    assert mine[0]["status"] == "reserved" and mine[0]["pickup_code"].startswith("LC-")
    assert _spent(client) == l["discounted_price"]


def test_expired_hold_releases_stock_and_late_payment_rechecks(client, pay_on):
    l = _open_listing(client)
    data = client.post(f"/api/last-call/listings/{l['id']}/reserve", json={"quantity": 1}).json()
    with database.SessionLocal() as db:
        db.execute(text("UPDATE surplus_reservations SET created_at = now() - interval '30 minutes' WHERE id = :id"), {"id": data["reservation"]["id"]})
        db.commit()
    assert client.get(f"/api/last-call/listings/{l['id']}").json()["listing"]["remaining"] == l["remaining"], "lapsed hold no longer counts"
    # Paying late still works while stock remains
    assert _verify(client, data["payment"]).json()["status"] == "confirmed"


def test_webhook_confirms_and_rejects_bad_signatures(client, anon, pay_on):
    _, _, data = _book(client)
    event = {"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_Webhook0001", "order_id": data["payment"]["order_id"]}}}}
    raw = json.dumps(event).encode()
    bad = anon.post("/api/payments/webhook", content=raw, headers={"x-razorpay-signature": "0" * 64, "content-type": "application/json"})
    assert bad.status_code == 400
    ok = anon.post("/api/payments/webhook", content=raw, headers={"x-razorpay-signature": _sig(WEBHOOK_SECRET, raw), "content-type": "application/json"})
    assert ok.status_code == 200
    assert [b["status"] for b in client.get("/api/experiences/bookings").json()["bookings"]] == ["confirmed"]


def test_meta_reports_payment_mode(client, pay_on):
    assert client.get("/api/meta").json()["payments"] == {"enabled": True, "mode": "test"}
