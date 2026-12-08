"""Ranking and Crave AI: hard constraints first, explainable scores, persisted conversations."""

from collections import Counter

SPICY = "I want something spicy, under ₹150, and preferably not too unhealthy."


def _items(client, **params):
    r = client.get("/api/discover/items", params={"page_size": 60, **params})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def test_hard_constraints_never_violated(student_with_dna):
    items = _items(student_with_dna, slot="lunch")
    assert items
    for it in items:
        assert it["diet"] == "veg", it["name"]
        assert "peanut" not in (it["nutrition"] or {}).get("allergens", []), it["name"]
        assert "mushroom" not in it["name"].lower()


def test_scores_are_normalised_and_sorted(student_with_dna):
    items = _items(student_with_dna)
    scores = [it["match"]["score"] for it in items]
    assert all(0 <= s <= 1 for s in scores)
    assert scores == sorted(scores, reverse=True)
    weights = items[0]["match"]["weights"]
    assert abs(sum(weights.values()) - 1.0) < 1e-6
    assert weights == {"preference": 0.35, "budget": 0.25, "availability": 0.20, "nutrition": 0.20}


def test_price_filter_and_sorting(client):
    cheap = _items(client, max_price=100, sort="price_asc")
    prices = [it["match"]["effective_price"] for it in cheap]
    assert prices and max(prices) <= 100
    assert prices == sorted(prices)


def test_open_now_filter_respects_demo_clock(client):
    late = _items(client, open_now=True, at="23:45")
    assert late and all(it["availability"]["is_open"] for it in late)
    morning = _items(client, open_now=True, at="04:30")
    assert len(morning) < len(late)


def test_crave_ai_central_demo(student_with_dna):
    c = student_with_dna
    conv = c.post("/api/crave/conversations").json()["conversation"]
    r = c.post(f"/api/crave/conversations/{conv['id']}/messages", json={"content": SPICY, "at": "23:45"})
    assert r.status_code == 201, r.text
    msg = r.json()["assistant_message"]
    recs = msg["recommendations"]
    assert 1 <= len(recs) <= 5
    for it in recs:
        assert it["match"]["effective_price"] <= 150
        assert it["spice_level"] >= 3
        assert it["diet"] == "veg"
        assert it["availability"]["is_open"]
        assert it["match"]["reasons"], "every pick must explain itself"
        assert it["recommendation_id"]
    # Diversity: at most two dishes from one restaurant.
    assert max(Counter(it["restaurant"]["id"] for it in recs).values()) <= 2
    meta = msg["meta"]
    assert meta["engine"] == "rule_based"  # no LLM key in tests
    assert meta["price_cap"] == 150 and meta["price_cap_source"] == "request"
    assert meta["pipeline"]["excluded"].get("price", 0) > 0
    # Every recommended name/price comes from the catalogue, never invented.
    for it in recs:
        detail = c.get(f"/api/items/{it['id']}").json()["item"]
        assert detail["name"] == it["name"] and detail["price"] == it["price"]


def test_conversation_is_persisted_and_owned(student_with_dna, anon):
    c = student_with_dna
    conv = c.post("/api/crave/conversations").json()["conversation"]
    c.post(f"/api/crave/conversations/{conv['id']}/messages", json={"content": "cheap late night snack"})
    full = c.get(f"/api/crave/conversations/{conv['id']}").json()
    assert [m["role"] for m in full["messages"]] == ["user", "assistant"]
    assert full["conversation"]["title"].startswith("cheap late night")
    # Another student can't read it.
    from tests.conftest import register

    register(anon)
    assert anon.get(f"/api/crave/conversations/{conv['id']}").status_code == 404


def test_feedback_and_select_logs_expense(student_with_dna):
    c = student_with_dna
    c.put("/api/pocket/budget", json={"monthly_limit": 4000, "daily_target": 200})
    conv = c.post("/api/crave/conversations").json()["conversation"]
    recs = c.post(f"/api/crave/conversations/{conv['id']}/messages", json={"content": SPICY, "at": "23:45"}).json()["assistant_message"]["recommendations"]
    first, second = recs[0], recs[1]
    assert c.post(f"/api/crave/recommendations/{second['recommendation_id']}/feedback", json={"vote": "down"}).status_code == 200
    before = c.get("/api/pocket/summary").json()["snapshot"]["spent_month"]
    r = c.post(f"/api/crave/recommendations/{first['recommendation_id']}/select", json={"log_expense": True})
    assert r.status_code == 200
    assert r.json()["expense_id"]
    after = c.get("/api/pocket/summary").json()["snapshot"]["spent_month"]
    assert round(after - before, 2) == round(first["match"]["effective_price"], 2)


def test_cannot_touch_someone_elses_recommendation(student_with_dna, anon):
    c = student_with_dna
    conv = c.post("/api/crave/conversations").json()["conversation"]
    rid = c.post(f"/api/crave/conversations/{conv['id']}/messages", json={"content": SPICY}).json()["assistant_message"]["recommendations"][0]["recommendation_id"]
    from tests.conftest import register

    register(anon)
    assert anon.post(f"/api/crave/recommendations/{rid}/feedback", json={"vote": "up"}).status_code == 404


def test_save_and_unsave_dish(client):
    item = _items(client)[0]
    assert client.post(f"/api/items/{item['id']}/save").status_code in (200, 201)
    assert any(s["id"] == item["id"] for s in client.get("/api/saved").json()["items"])
    assert client.delete(f"/api/items/{item['id']}/save").status_code in (200, 204)
    assert not any(s["id"] == item["id"] for s in client.get("/api/saved").json()["items"])
