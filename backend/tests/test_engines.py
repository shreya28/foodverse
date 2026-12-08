"""Unit tests for the decision engines: availability, intent parsing, preference rules."""

from datetime import datetime, time
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from app.services.availability_engine import availability, meal_slot, resolve_now
from app.services.intent import parse_rule_based
from app.services.preference_engine import diet_allows

IST = ZoneInfo("Asia/Kolkata")


def sched(dow: int, open_t: str, close_t: str):
    h1, m1 = map(int, open_t.split(":"))
    h2, m2 = map(int, close_t.split(":"))
    return SimpleNamespace(day_of_week=dow, open_time=time(h1, m1), close_time=time(h2, m2))


# 2026-12-07 is a Monday (weekday 0).
def at(h: int, m: int = 0, day: int = 7) -> datetime:
    return datetime(2026, 12, day, h, m, tzinfo=IST)


class TestAvailability:
    def test_open_inside_window(self):
        a = availability([sched(0, "11:00", "23:00")], at(12))
        assert a.is_open and a.closes_at == "23:00"

    def test_closed_before_window_reports_next_opening(self):
        a = availability([sched(0, "11:00", "23:00")], at(9))
        assert not a.is_open and a.opens_at is not None
        assert a.minutes_to_open == 120

    def test_overnight_window_open_before_midnight(self):
        a = availability([sched(0, "19:00", "03:00")], at(23, 45))
        assert a.is_open and a.closes_at == "03:00"

    def test_overnight_window_still_open_after_midnight_next_day(self):
        # Tuesday 01:30, served by Monday's 19:00-03:00 window.
        a = availability([sched(0, "19:00", "03:00")], at(1, 30, day=8))
        assert a.is_open

    def test_overnight_window_closed_after_close(self):
        a = availability([sched(0, "19:00", "03:00")], at(4, 0, day=8))
        assert not a.is_open

    def test_meal_slots(self):
        assert meal_slot(at(8)) == "breakfast"
        assert meal_slot(at(13)) == "lunch"
        assert meal_slot(at(19, 30)) == "evening"
        assert meal_slot(at(23, 45)) == "late_night"
        assert meal_slot(at(2)) == "late_night"

    def test_demo_clock_parses_hhmm_and_ignores_garbage(self):
        assert resolve_now("23:45").strftime("%H:%M") == "23:45"
        assert resolve_now("not-a-time").tzinfo is not None


class TestIntent:
    def test_central_demo_prompt(self):
        i = parse_rule_based("I want something spicy, under ₹150, and preferably not too unhealthy.")
        assert "spicy" in i.flavours
        assert i.max_price == 150
        assert i.nutrition_priority == "light"

    def test_protein_and_budget_words(self):
        i = parse_rule_based("high protein dinner below 200 rupees")
        assert i.nutrition_priority == "high_protein"
        assert i.max_price == 200

    def test_open_now_and_cuisine(self):
        i = parse_rule_based("any chinese place open now?")
        assert "chinese" in i.cuisines
        assert i.availability == "open_now"

    def test_plain_text_gives_neutral_intent(self):
        i = parse_rule_based("hello")
        assert i.max_price is None and i.flavours == []


def dish(diet: str, tags: list[str] | None = None):
    return SimpleNamespace(diet=diet, diet_tags=tags or [])


class TestDietRules:
    def test_vegetarian_excludes_egg_and_meat(self):
        assert diet_allows(dish("veg"), "vegetarian")
        assert not diet_allows(dish("egg"), "vegetarian")
        assert not diet_allows(dish("non_veg"), "vegetarian")

    def test_eggetarian_allows_egg(self):
        assert diet_allows(dish("egg"), "eggetarian")
        assert not diet_allows(dish("non_veg"), "eggetarian")

    def test_vegan_and_jain_need_tags(self):
        assert not diet_allows(dish("veg"), "vegan")
        assert diet_allows(dish("veg", ["vegan"]), "vegan")
        assert diet_allows(dish("veg", ["jain"]), "jain")
