"""Synthetic training and evaluation data (SYNTHETIC — not real student behaviour).

FoodVerse has no real usage history yet (only demo accounts), so collaborative filtering and
forecasting cannot be trained or evaluated on real data. This module simulates students over the
real demo catalogue with a fixed random seed, so every run is reproducible.

The simulation has known structure (cuisine preferences, spice tolerance, price sensitivity,
vegetarian share, meal-time habits). Metrics computed on it measure how well a model recovers
that structure; they say nothing about real-world accuracy, and every report labels them so.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np

SEED = 20261209
CUISINES = ["south_indian", "north_indian", "biryani", "chinese", "italian", "fast_food", "healthy", "desserts", "beverages", "street_food"]
# Hour-of-day weights for an order, per meal slot (IST).
SLOT_HOURS = {"breakfast": [7, 8, 9, 10], "lunch": [12, 13, 14], "evening": [16, 17, 18, 19], "late_night": [21, 22, 23, 0]}
SLOT_P = {"breakfast": 0.18, "lunch": 0.34, "evening": 0.26, "late_night": 0.22}


@dataclass
class SimItem:
    id: str
    cuisine: str
    category: str
    diet: str
    price: float
    spice: int
    slots: list[str]
    rating: float


@dataclass
class SimUser:
    id: str
    cuisine_pref: dict[str, float]
    veg_only: bool
    spice_tol: int
    budget: float
    activity: float  # orders per day
    declared_cuisines: list[str] = field(default_factory=list)  # what they would tick in Food DNA (noisy)


@dataclass
class SimEvent:
    user_id: str
    item_id: str
    at: datetime
    price: float


@dataclass
class SimData:
    users: list[SimUser]
    items: list[SimItem]
    events: list[SimEvent]
    start: datetime
    days: int
    synthetic: bool = True


def items_from_catalogue(rows) -> list[SimItem]:
    return [SimItem(str(r.id), r.cuisine, r.category, r.diet, float(r.price), r.spice_level, list(r.meal_slots), float(r.demo_rating or 4.0))
            for r in rows]


def simulate(items: list[SimItem], n_users: int = 400, days: int = 120, seed: int = SEED, end: datetime | None = None) -> SimData:
    rng = np.random.default_rng(seed)
    # Simulated clock is IST, so meal hours match how the app buckets real data.
    end = (end or datetime.now(ZoneInfo("Asia/Kolkata"))).replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(days=days)
    users: list[SimUser] = []
    for u in range(n_users):
        pref = rng.dirichlet(np.full(len(CUISINES), 0.45))
        cp = dict(zip(CUISINES, pref.tolist(), strict=True))
        top = sorted(cp, key=cp.get, reverse=True)
        declared = top[:2] if rng.random() < 0.8 else [top[0], CUISINES[rng.integers(len(CUISINES))]]
        users.append(SimUser(
            id=f"synthetic-user-{u:04d}", cuisine_pref=cp, veg_only=bool(rng.random() < 0.45),
            spice_tol=int(rng.integers(1, 6)), budget=float(np.clip(rng.lognormal(np.log(130), 0.35), 50, 400)),
            activity=float(np.clip(rng.gamma(2.0, 0.45), 0.1, 3.0)), declared_cuisines=declared,
        ))
    item_arr = items
    events: list[SimEvent] = []
    dow_factor = np.array([1.0, 0.95, 0.95, 1.0, 1.15, 1.3, 1.2])  # Mon..Sun
    for user in users:
        eligible = [i for i in item_arr if not (user.veg_only and i.diet != "veg")]
        if not eligible:
            continue
        base = np.array([
            np.log(user.cuisine_pref.get(i.cuisine, 1e-3) + 1e-3)
            - 0.45 * max(0, i.spice - user.spice_tol)
            - 1.6 * max(0.0, (i.price - user.budget) / user.budget)
            + 0.35 * (i.rating - 4.0)
            for i in eligible
        ])
        for d in range(days):
            day = start + timedelta(days=d)
            n = rng.poisson(user.activity * dow_factor[day.weekday()])
            for _ in range(n):
                slot = rng.choice(list(SLOT_P), p=list(SLOT_P.values()))
                in_slot = np.array([slot in i.slots for i in eligible])
                utility = base + np.where(in_slot, 0.0, -2.5) + rng.gumbel(size=len(eligible))
                pick = eligible[int(np.argmax(utility))]
                hour = int(rng.choice(SLOT_HOURS[slot]))
                at = day.replace(hour=hour) + timedelta(minutes=int(rng.integers(0, 60)))
                if hour == 0:
                    at += timedelta(days=1)
                events.append(SimEvent(user.id, pick.id, at, pick.price))
    events.sort(key=lambda e: e.at)
    return SimData(users=users, items=items, events=events, start=start, days=days)
