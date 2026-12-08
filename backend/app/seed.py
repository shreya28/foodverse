"""Seed the demo database.

    python -m app.seed            # insert demo data if it is not there yet
    python -m app.seed --reset    # wipe every table, then seed again (development only)

Refuses to run when ENVIRONMENT=production. The demo account password is read from
DEMO_PASSWORD; it is never hardcoded.
"""

import random
import re
import sys
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import Base, SessionLocal, get_engine
from app.core.security import hash_password
from app.models import (
    Budget,
    Expense,
    Experience,
    FoodItem,
    FoodPreference,
    NutritionInformation,
    Recommendation,
    RecommendationFeedback,
    Restaurant,
    RestaurantSchedule,
    SavedFoodItem,
    StudentProfile,
    SurplusListing,
    User,
)
from app.seed_data import EXPERIENCES, IMG, ITEMS, RESTAURANTS, SCHEDULES, SURPLUS
from app.services.availability_engine import resolve_now

DEMO_EMAIL = "demo.student@example.com"
SOURCE_NOTE = "Estimated for a typical serving of this recipe; not lab-verified."


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _t(s: str) -> time:
    h, m = (int(x) for x in s.split(":"))
    return time(h, m)


def seed_catalogue(db: Session) -> None:
    by_slug: dict[str, Restaurant] = {}
    for r in RESTAURANTS:
        rest = Restaurant(
            slug=r["slug"], name=r["name"], area=r["area"], cuisines=r["cuisines"], description=r["description"],
            image_url=IMG[r["image"]], distance_km=r["distance_km"], demo_rating=r["rating"], is_demo=True,
        )
        for dow in range(7):
            for o, c in SCHEDULES[r["schedule"]]:
                rest.schedules.append(RestaurantSchedule(day_of_week=dow, open_time=_t(o), close_time=_t(c)))
        db.add(rest)
        by_slug[r["slug"]] = rest
    db.flush()

    for (rslug, name, cuisine, category, price, img, diet, diet_tags, flavours, spice, prep, slots, rating, desc, nut, ingredients, allergens) in ITEMS:
        cal, protein, carbs, fat, fibre = nut
        item = FoodItem(
            restaurant_id=by_slug[rslug].id, slug=f"{rslug}-{slugify(name)}", name=name, description=desc, cuisine=cuisine,
            category=category, price=Decimal(price), image_url=IMG[img], diet=diet, diet_tags=diet_tags, flavour_tags=flavours,
            spice_level=spice, prep_minutes=prep, meal_slots=slots, demo_rating=rating, is_demo=True,
        )
        item.nutrition = NutritionInformation(
            calories=cal, protein_g=protein, carbs_g=carbs, fat_g=fat, fibre_g=fibre, ingredients=ingredients,
            allergens=allergens, source_type="estimate", source_note=SOURCE_NOTE,
        )
        db.add(item)
    db.flush()

    for e in EXPERIENCES:
        db.add(Experience(
            slug=e["slug"], title=e["title"], kind=e["kind"], occasions=e["occasions"], cuisine=e["cuisine"], summary=e["summary"],
            description=e["description"], highlights=e["highlights"], image_url=IMG[e["image"]], venue_name=e["venue"], area=e["area"],
            price_per_person=Decimal(e["price"]), min_group=e["min"], max_group=e["max"], duration_minutes=e["duration"],
            time_slots=e["slots"], demo_rating=e["rating"], is_demo=True,
        ))
    seed_surplus(db, by_slug)


def seed_surplus(db: Session, by_slug: dict[str, Restaurant]) -> None:
    now = resolve_now()
    items = {(i.restaurant_id, i.name): i for i in db.scalars(select(FoodItem))}
    for rslug, item_name, title, desc, original, discounted, qty, starts_in, window, img in SURPLUS:
        rest = by_slug[rslug]
        item = items.get((rest.id, item_name)) if item_name else None
        start = now + timedelta(minutes=starts_in)
        db.add(SurplusListing(
            restaurant_id=rest.id, food_item_id=item.id if item else None, title=title, description=desc, image_url=IMG[img],
            original_price=Decimal(original), discounted_price=Decimal(discounted), quantity_total=qty,
            collect_from=start, collect_until=start + timedelta(minutes=window), best_before=start + timedelta(minutes=window + 120),
            diet=item.diet if item else "veg", diet_tags=item.diet_tags if item else [], status="active", is_demo=True,
        ))


def seed_demo_student(db: Session, password: str) -> None:
    rng = random.Random(20261208)  # deterministic demo history
    user = User(email=DEMO_EMAIL, full_name="Ananya Rao", password_hash=hash_password(password), is_demo=True)
    db.add(user)
    db.flush()
    db.add(StudentProfile(user_id=user.id, campus="SRMIST Kattankulathur", hostel="Paari Hostel (demo)", department="Computer Science", year_of_study=3))
    db.add(FoodPreference(
        user_id=user.id, cuisines=["south_indian", "chinese", "biryani", "healthy"], categories=["meal", "snack"],
        diet_type="any", allergies=["peanut"], dislikes=["mushroom"], spice_level=4, budget_min=60, budget_max=180,
        meal_slots=["breakfast", "lunch", "late_night"], nutrition_priority="balanced", onboarding_completed=True,
    ))

    now = resolve_now()
    this_month = now.date().replace(day=1)
    items = list(db.scalars(select(FoodItem)))
    notes = {
        "meals": ["Lunch at Chettinad Mess", "Mini meals", "Dinner with roommates", "Biryani night", "Protein bowl"],
        "snacks": ["Momos after lab", "Samosa chaat", "Fries", "Pani puri"],
        "beverages": ["Chai x2", "Filter coffee", "Cold coffee", "Smoothie"],
        "late_night": ["Midnight Maggi", "Late-night biryani", "Brownie run"],
        "groceries": ["Instant noodles and fruit", "Snacks for the room"],
        "dining_out": ["Pizza with the club", "Birthday dinner"],
    }
    weights = [("meals", 0.42), ("snacks", 0.18), ("beverages", 0.14), ("late_night", 0.12), ("groceries", 0.08), ("dining_out", 0.06)]
    amount_ranges = {"meals": (90, 220), "snacks": (40, 130), "beverages": (20, 110), "late_night": (70, 190), "groceries": (120, 320), "dining_out": (250, 480)}

    def pick_category() -> str:
        x, acc = rng.random(), 0.0
        for c, w in weights:
            acc += w
            if x <= acc:
                return c
        return "meals"

    # Six months of budgets + expenses (past months near budget; current month on track)
    for back in range(5, -1, -1):
        y, m = this_month.year, this_month.month - back
        while m <= 0:
            y, m = y - 1, m + 12
        start = date(y, m, 1)
        db.add(Budget(user_id=user.id, month=start, monthly_limit=Decimal(4000), weekly_limit=Decimal(1000) if back == 0 else None,
                      daily_target=Decimal(150) if back == 0 else None, alert_threshold_pct=80))
        last_day = now.date() if back == 0 else (date(y + (m // 12), m % 12 + 1, 1) - timedelta(days=1))
        target = rng.uniform(3300, 4300) if back else None
        spent = Decimal(0)
        d = start
        while d <= last_day:
            if d == now.date():
                # Keep today light so the daily target still has room for the live demo
                db.add(Expense(user_id=user.id, amount=Decimal(30), category="beverages", note="Filter coffee",
                               spent_at=datetime(d.year, d.month, d.day, 8, 15, tzinfo=now.tzinfo), source="manual"))
                break
            per_day = rng.choice([1, 1, 2, 2, 2, 3])
            for _ in range(per_day):
                cat = pick_category()
                lo, hi = amount_ranges[cat]
                amt = Decimal(rng.randrange(lo, hi + 1, 5))
                if target and spent + amt > Decimal(str(target)):
                    break
                hour = {"late_night": rng.choice([23, 0, 1]), "beverages": rng.choice([8, 16, 21])}.get(cat, rng.choice([9, 13, 14, 19, 20]))
                when = datetime(d.year, d.month, d.day, hour % 24, rng.choice([0, 15, 30, 45]), tzinfo=now.tzinfo)
                if when > now:
                    continue
                db.add(Expense(user_id=user.id, amount=amt, category=cat, note=rng.choice(notes[cat]), spent_at=when, source="manual"))
                spent += amt
            d += timedelta(days=1)

    # Saved favourites and some recommendation history with feedback
    fav_names = ["Ghee Podi Masala Dosa", "Chicken Dum Biryani", "Steamed Chicken Momos (8)", "Grilled Chicken Protein Bowl", "Egg Maggi"]
    favs = [i for i in items if i.name in fav_names]
    for i in favs:
        db.add(SavedFoodItem(user_id=user.id, food_item_id=i.id))
    for n, i in enumerate(rng.sample(items, 8)):
        rec = Recommendation(user_id=user.id, food_item_id=i.id, source="home", rank=n + 1, score=round(rng.uniform(0.62, 0.9), 3),
                             breakdown={"preference": 0.8, "budget": 0.7, "availability": 1.0, "nutrition": 0.6}, reasons=["Seeded demo history"],
                             created_at=now - timedelta(days=rng.randint(1, 20)))
        db.add(rec)
        db.flush()
        if n < 4:
            db.add(RecommendationFeedback(recommendation_id=rec.id, user_id=user.id, vote="up" if n != 2 else "down"))


def reset(db: Session) -> None:
    tables = ", ".join(f'"{t.name}"' for t in reversed(Base.metadata.sorted_tables))
    db.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    db.commit()


def run(do_reset: bool = False) -> None:
    s = get_settings()
    if s.environment == "production":
        sys.exit("Refusing to seed demo data in production.")
    if not s.demo_password or len(s.demo_password) < 10:
        sys.exit("Set DEMO_PASSWORD (10+ characters) in backend/.env before seeding.")
    get_engine()
    db = SessionLocal()
    try:
        if do_reset:
            reset(db)
        if db.scalar(select(Restaurant).limit(1)) is None:
            seed_catalogue(db)
            print("Seeded demo catalogue.")
        if db.scalar(select(User).where(User.email == DEMO_EMAIL)) is None:
            seed_demo_student(db, s.demo_password)
            print(f"Seeded demo student {DEMO_EMAIL}.")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    run(do_reset="--reset" in sys.argv)
