"""Food DNA, Pocket, NutriLens, Last Call and Experiences."""

from datetime import date, timedelta


# ------------------------------------------------------------------ Food DNA


def test_food_dna_roundtrip(student_with_dna):
    dna = student_with_dna.get("/api/food-dna").json()
    dna = dna.get("food_dna", dna)
    assert dna["diet_type"] == "vegetarian"
    assert dna["allergies"] == ["peanut"]
    assert dna["onboarding_completed"] is True
    me = student_with_dna.get("/api/auth/me").json()["user"]
    assert me["onboarding_completed"] is True


def test_food_dna_rejects_invalid_values(client):
    assert client.put("/api/food-dna", json={"diet_type": "carnivore"}).status_code == 422
    assert client.put("/api/food-dna", json={"spice_level": 9}).status_code == 422
    assert client.put("/api/food-dna", json={"budget_min": 300, "budget_max": 100}).status_code == 422


def test_food_dna_insights(student_with_dna):
    r = student_with_dna.get("/api/food-dna/insights")
    assert r.status_code == 200


# ------------------------------------------------------------------ Pocket


def test_budget_and_expense_crud_updates_snapshot(client):
    assert client.put("/api/pocket/budget", json={"monthly_limit": 3000, "weekly_limit": 800, "daily_target": 120}).status_code == 200
    snap = client.get("/api/pocket/summary").json()["snapshot"]
    assert snap["has_budget"] and snap["monthly_limit"] == 3000 and snap["spent_month"] == 0

    e = client.post("/api/pocket/expenses", json={"amount": 95.5, "category": "meals", "note": "Mess extra"}).json()["expense"]
    snap = client.get("/api/pocket/summary").json()["snapshot"]
    assert snap["spent_today"] == 95.5 and snap["remaining_month"] == 3000 - 95.5
    assert snap["remaining_today"] == 120 - 95.5

    assert client.patch(f"/api/pocket/expenses/{e['id']}", json={"amount": 150}).status_code == 200
    snap = client.get("/api/pocket/summary").json()["snapshot"]
    assert snap["spent_month"] == 150
    assert any(a["title"] == "Today's target crossed" for a in snap["alerts"]), "over the daily target should alert"

    assert client.delete(f"/api/pocket/expenses/{e['id']}").status_code == 204
    assert client.get("/api/pocket/summary").json()["snapshot"]["spent_month"] == 0


def test_budget_validation(client):
    assert client.put("/api/pocket/budget", json={"monthly_limit": 1000, "weekly_limit": 2000}).status_code == 422
    assert client.put("/api/pocket/budget", json={"monthly_limit": -5}).status_code == 422
    assert client.post("/api/pocket/expenses", json={"amount": 0, "category": "meals"}).status_code == 422
    assert client.post("/api/pocket/expenses", json={"amount": 10, "category": "rent"}).status_code == 422


def test_expenses_are_private(client, anon):
    e = client.post("/api/pocket/expenses", json={"amount": 40, "category": "snacks"}).json()["expense"]
    from tests.conftest import register

    register(anon)
    assert anon.patch(f"/api/pocket/expenses/{e['id']}", json={"amount": 1}).status_code == 404
    assert anon.delete(f"/api/pocket/expenses/{e['id']}").status_code == 404


def test_affordable_respects_remaining_budget(client):
    client.put("/api/pocket/budget", json={"monthly_limit": 3000, "daily_target": 100})
    client.post("/api/pocket/expenses", json={"amount": 30, "category": "beverages"})
    r = client.get("/api/pocket/affordable").json()
    assert r["cap"] <= 70 + 1e-6
    assert all(i["match"]["effective_price"] <= r["cap"] + 1e-6 for i in r["items"])


# ------------------------------------------------------------------ NutriLens


def test_nutrition_compare(client):
    items = client.get("/api/nutrition/items").json()["items"]
    ids = [items[0]["id"], items[1]["id"]]
    r = client.get("/api/nutrition/compare", params={"ids": ",".join(ids)})
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["items"]) == 2
    assert body["disclaimer"]
    for it in body["items"]:
        assert it["nutrition"]["source_type"] in ("estimate", "verified")
        assert it["protein_per_100kcal"] >= 0


def test_nutrition_compare_needs_two(client):
    items = client.get("/api/nutrition/items").json()["items"]
    assert client.get("/api/nutrition/compare", params={"ids": items[0]["id"]}).status_code in (400, 422)


# ------------------------------------------------------------------ Last Call


def _open_listing(client):
    listings = client.get("/api/last-call/listings").json()["listings"]
    return next(l for l in listings if l["state"] == "collecting" and l["remaining"] >= 2)


def test_reserve_decrements_stock_and_cancel_restores_and_unlogs(client):
    l = _open_listing(client)
    before_spent = client.get("/api/pocket/summary").json()["snapshot"]["spent_month"]
    r = client.post(f"/api/last-call/listings/{l['id']}/reserve", json={"quantity": 2, "log_expense": True})
    assert r.status_code == 201, r.text
    res = r.json()["reservation"]
    assert res["pickup_code"] and res["quantity"] == 2
    after = client.get(f"/api/last-call/listings/{l['id']}").json()["listing"]
    assert after["remaining"] == l["remaining"] - 2
    spent = client.get("/api/pocket/summary").json()["snapshot"]["spent_month"]
    assert round(spent - before_spent, 2) == round(2 * l["discounted_price"], 2)

    assert client.post(f"/api/last-call/reservations/{res['id']}/cancel").status_code == 200
    assert client.get(f"/api/last-call/listings/{l['id']}").json()["listing"]["remaining"] == l["remaining"]
    assert client.get("/api/pocket/summary").json()["snapshot"]["spent_month"] == before_spent


def test_reserve_limits(client):
    l = _open_listing(client)
    assert client.post(f"/api/last-call/listings/{l['id']}/reserve", json={"quantity": 4}).status_code == 422
    over = client.post(f"/api/last-call/listings/{l['id']}/reserve", json={"quantity": l["remaining"] + 1 if l["remaining"] < 3 else 3})
    if l["remaining"] < 3:
        assert over.status_code in (409, 422)


# ------------------------------------------------------------------ Experiences


def test_book_and_cancel_experience(client):
    exps = client.get("/api/experiences").json()["experiences"]
    e = exps[0]
    when = (date.today() + timedelta(days=7)).isoformat()
    body = {"group_size": max(e["min_group"], 2), "booking_date": when, "time_slot": e["time_slots"][0], "log_expense": True}
    r = client.post(f"/api/experiences/{e['id']}/book", json=body)
    assert r.status_code == 201, r.text
    b = r.json()["booking"]
    assert b["reference"] and b["status"] == "confirmed"
    assert b["total"] == body["group_size"] * e["price_per_person"]
    assert client.get("/api/pocket/summary").json()["snapshot"]["spent_month"] == e["price_per_person"]
    assert client.post(f"/api/experiences/bookings/{b['id']}/cancel").status_code == 200
    assert client.get("/api/pocket/summary").json()["snapshot"]["spent_month"] == 0


def test_booking_validation(client):
    e = client.get("/api/experiences").json()["experiences"][0]
    past = (date.today() - timedelta(days=1)).isoformat()
    far = (date.today() + timedelta(days=90)).isoformat()
    ok = (date.today() + timedelta(days=3)).isoformat()
    base = {"group_size": e["min_group"], "time_slot": e["time_slots"][0]}
    assert client.post(f"/api/experiences/{e['id']}/book", json={**base, "booking_date": past}).status_code in (400, 422)
    assert client.post(f"/api/experiences/{e['id']}/book", json={**base, "booking_date": far}).status_code in (400, 422)
    assert client.post(f"/api/experiences/{e['id']}/book", json={**base, "booking_date": ok, "time_slot": "03:33"}).status_code in (400, 422)
    assert client.post(f"/api/experiences/{e['id']}/book", json={**base, "booking_date": ok, "group_size": e["max_group"] + 1}).status_code in (400, 422)
