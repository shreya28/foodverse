"""Live Swiggy dishes in the agents and Crave AI chat. Swiggy is mocked: no network calls."""

import pytest

from app.core.config import get_settings
from app.integrations import swiggy_mcp
from app.services import live_swiggy
from app.services.intent import parse_rule_based


def _item(mid, name, price, veg=True, stock=1, eta=20, rest="Potheri Dosa Corner", rating="4.3"):
    return {"name": name, "price": price, "isVeg": veg, "menu_item_id": mid, "inStock": stock, "rating": rating,
            "restaurant_id": "r" + mid, "restaurant_name": rest, "restaurant_area": "Potheri", "deliveryTimeMinutes": eta,
            "deliveryTimeRange": f"{eta}-{eta + 5} MINS", "restaurant_rating": "4.2", "distanceKm": 1.2}


MENU = [
    _item("1", "Ghee Podi Dosa", 90),
    _item("2", "Chicken 65", 140, veg=False),
    _item("3", "Mushroom Pepper Fry", 120),
    _item("4", "Paneer Butter Masala", 260),
    _item("5", "Peanut Chutney Idli", 70),
    _item("6", "Rava Dosa", 100, stock=0),
    _item("7", "Slow Thali", 110, eta=45),
    _item("8", "Onion Uttapam", 95, rest="Geetham Veg (Ad)"),
]


@pytest.fixture
def live(monkeypatch, tmp_path):
    """Pretend MCP mode is on with a stored token and record every search sent to Swiggy."""
    monkeypatch.setenv("DATA_MODE", "mcp")
    monkeypatch.setenv("SWIGGY_MCP_ACCESS_TOKEN", "test-token")
    get_settings.cache_clear()
    live_swiggy._cache.clear()
    calls = []

    def fake_call(self, server, tool, args):
        calls.append((server, tool, args))
        return swiggy_mcp.McpResult(server, tool, {"items": MENU})

    monkeypatch.setattr(swiggy_mcp.SwiggyMcpClient, "call", fake_call)
    monkeypatch.setattr(swiggy_mcp, "_client", None)
    yield calls
    get_settings.cache_clear()
    live_swiggy._cache.clear()


def test_hard_rules_apply_to_live_dishes(live):
    intent = parse_rule_based("spicy south indian")
    res = live_swiggy.live_dishes(intent, diet_type="vegetarian", allergies=["peanut"], dislikes=["mushroom"],
                                  cap=150, minutes_available=40, limit=10)
    names = [d["name"] for d in res.dishes]
    assert res.available and set(names) == {"Ghee Podi Dosa", "Onion Uttapam"}
    assert res.excluded == {"not_veg": 1, "avoid_word": 2, "over_cap": 1, "out_of_stock": 1, "too_slow": 1}
    server, tool, args = live[0]
    assert (server, tool) == ("food", "search_menu") and args["vegFilter"] == 1
    assert args["latitude"] == pytest.approx(12.8231) and "addressId" not in args  # campus, not saved addresses
    sponsored = next(d for d in res.dishes if d["name"] == "Onion Uttapam")
    assert sponsored["sponsored"] and sponsored["restaurant"]["name"] == "Geetham Veg"
    assert "Sponsored listing on Swiggy" in sponsored["why"]
    assert all("ingredients not verified" in " ".join(d["why"]) for d in res.dishes)


def test_results_are_cached_briefly(live):
    intent = parse_rule_based("dosa")
    live_swiggy.live_dishes(intent)
    live_swiggy.live_dishes(intent)
    assert len(live) == len(live_swiggy.queries_for(intent))


def test_unavailable_mcp_falls_back(monkeypatch, live):
    def boom(self, *a):
        raise swiggy_mcp.McpUnavailable("rate limited (Retry-After 30s)")

    monkeypatch.setattr(swiggy_mcp.SwiggyMcpClient, "call", boom)
    res = live_swiggy.live_dishes(parse_rule_based("dosa"))
    assert not res.available and "demo catalogue" in res.reason


def test_demo_mode_never_calls_swiggy(monkeypatch):
    monkeypatch.setenv("DATA_MODE", "demo")
    get_settings.cache_clear()
    try:
        assert not live_swiggy.live_dishes(parse_rule_based("dosa")).available
    finally:
        get_settings.cache_clear()


def test_agents_lead_with_live_picks_and_log_them(student_with_dna, live):
    r = student_with_dna.post("/api/v1/agents/orchestrate",
                              json={"message": "I have ₹150 left, something spicy south indian, class in 40 minutes"})
    assert r.status_code == 201, r.text
    t = r.json()
    res = t["result"]
    assert "swiggy_live" in [s["agent"] for s in t["plan"]["steps"]]
    assert res["picks_source"] == "swiggy_live"
    assert [p["name"] for p in res["picks"]] and all(p["source"] == "swiggy_live" for p in res["picks"])
    assert all(p["price"] <= 150 and p["nutrition"] is None and p["spice_level"] is None for p in res["picks"])
    assert "Live data from Swiggy MCP" in res["disclaimer"]
    action = res["proposed_actions"][0]
    c = student_with_dna.post(f"/api/v1/agents/actions/{action['action_id']}/confirm")
    assert c.status_code == 200, c.text
    assert c.json()["amount"] == res["picks"][0]["price"]


def test_agents_fall_back_to_demo_when_live_is_empty(student_with_dna, monkeypatch, live):
    monkeypatch.setattr(swiggy_mcp.SwiggyMcpClient, "call",
                        lambda self, s, t, a: swiggy_mcp.McpResult(s, t, {"items": []}))
    res = student_with_dna.post("/api/v1/agents/orchestrate", json={"message": "spicy dosa under ₹150"}).json()["result"]
    assert res["picks_source"] == "demo"
    assert any("demo catalogue" in n for n in res["notes"])


def test_crave_chat_adds_a_live_section(student_with_dna, live):
    cid = student_with_dna.post("/api/crave/conversations").json()["conversation"]["id"]
    r = student_with_dna.post(f"/api/crave/conversations/{cid}/messages", json={"content": "spicy dosa under ₹150"})
    assert r.status_code in (200, 201), r.text
    msg = r.json()["assistant_message"]
    assert msg["meta"]["live"]["available"] and msg["meta"]["live"]["dishes"]
    assert "Live on Swiggy near campus" in msg["content"]


def test_named_cuisine_is_not_diluted_by_food_dna():
    from app.services.intent import parse_rule_based

    intent = parse_rule_based("Something spicy and South Indian under ₹150")
    assert live_swiggy.queries_for(intent, ["south_indian", "chinese"]) == ["spicy dosa"]
    assert live_swiggy.queries_for(parse_rule_based("I'm hungry"), ["chinese", "biryani"]) == ["noodles", "biryani"]
