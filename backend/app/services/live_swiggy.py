"""Live dishes from Swiggy MCP (Food server), filtered by the same hard rules FoodVerse applies to
its own catalogue wherever Swiggy's data allows it.

What Swiggy's `search_menu` returns (checked 2026-12-15): dish name, price, isVeg, inStock, rating,
restaurant name/area/rating, distance and delivery time. It does NOT return spice level, cuisine,
ingredients, allergens or nutrition, so those are never claimed for live dishes: allergen and dislike
checks are by dish name only and are labelled as such.

Searches use the campus location (public coordinates), not the student's saved Swiggy addresses.
Read-only: nothing here creates carts or orders. Any failure returns an empty result with a reason,
and callers fall back to the clearly labelled demo catalogue.
"""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from app.core.config import get_settings
from app.integrations import swiggy_mcp

log = logging.getLogger("foodverse.live")

EAT_MINUTES = 10
CACHE_SECONDS = 180
SOURCE_NOTE = "Live data from Swiggy MCP. Prices and delivery times come from Swiggy; nutrition and spice level aren't provided."

# search_menu matches dish names, not cuisine names ("south indian" returns nothing, "dosa" does;
# checked live 2026-12-15), so each cuisine maps to a common dish word.
CUISINE_QUERIES = {
    "south_indian": "dosa", "north_indian": "paneer", "biryani": "biryani", "chinese": "noodles",
    "italian": "pizza", "fast_food": "burger", "healthy": "salad", "desserts": "ice cream", "beverages": "coffee",
    "street_food": "chaat",
}
STRICT_VEG = {"vegetarian", "vegan", "jain"}

_cache: dict[tuple, tuple[float, list[dict]]] = {}


@dataclass
class LiveResult:
    available: bool
    queries: list[str] = field(default_factory=list)
    dishes: list[dict] = field(default_factory=list)
    considered: int = 0
    excluded: dict[str, int] = field(default_factory=dict)
    reason: str = ""

    def payload(self) -> dict:
        return {"available": self.available, "queries": self.queries, "dishes": self.dishes, "considered": self.considered,
                "excluded": self.excluded, "reason": self.reason, "source_note": SOURCE_NOTE if self.available else ""}


def enabled() -> bool:
    return get_settings().mcp_enabled


def queries_for(intent, preferred_cuisines: list[str] | None = None) -> list[str]:
    """Up to two Swiggy dish queries: dish words from the craving, then its cuisines, then the student's
    Food DNA cuisines. "spicy" is prefixed when the craving asks for it."""
    qs: list[str] = []
    for k in intent.keywords[:2]:
        qs.append(k)
    # Food DNA cuisines only fill in when the request names no cuisine or dish: "South Indian" must not
    # also search noodles just because the student likes Chinese.
    asked = list(intent.cuisines)
    for c in asked if (asked or qs) else list(preferred_cuisines or []):
        q = CUISINE_QUERIES.get(c)
        if q and q not in qs:
            qs.append(q)
    if not qs:
        qs.append("meals")
    qs = qs[:2]
    if "spicy" in intent.flavours and not qs[0].startswith("spicy"):
        qs[0] = f"spicy {qs[0]}"
    return qs


def _search(query: str, veg_only: bool) -> list[dict]:
    key = (query, veg_only)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    s = get_settings()
    args = {"query": query, "latitude": s.campus_latitude, "longitude": s.campus_longitude}
    if veg_only:
        args["vegFilter"] = 1
    res = swiggy_mcp.client().call("food", "search_menu", args)
    items = (res.data or {}).get("items", []) if isinstance(res.data, dict) else []
    _cache[key] = (time.time(), items)
    return items


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def normalise(raw: dict, query: str) -> dict | None:
    name, price = raw.get("name"), _num(raw.get("price"))
    if not name or price is None or not raw.get("menu_item_id"):
        return None
    restaurant = str(raw.get("restaurant_name") or "")
    return {
        "id": f"swiggy:{raw['menu_item_id']}", "source": "swiggy_live", "name": name, "price": price,
        "veg": bool(raw.get("isVeg")), "in_stock": bool(raw.get("inStock", 1)), "rating": _num(raw.get("rating")),
        "badge": raw.get("badgeText") or None, "image_url": raw.get("imageUrl") or None,
        "restaurant": {"id": str(raw.get("restaurant_id") or ""), "name": restaurant.replace(" (Ad)", ""),
                       "area": raw.get("restaurant_area") or "", "rating": _num(raw.get("restaurant_rating")),
                       "rating_count": raw.get("restaurant_rating_count") or None, "distance_km": _num(raw.get("distanceKm"))},
        "sponsored": "(Ad)" in restaurant, "delivery_minutes": _num(raw.get("deliveryTimeMinutes")),
        "delivery_range": raw.get("deliveryTimeRange") or None, "query": query,
    }


def live_dishes(intent, *, diet_type: str = "any", allergies: list[str] | None = None, dislikes: list[str] | None = None,
                cap: float | None = None, minutes_available: int | None = None, limit: int = 5,
                preferred_cuisines: list[str] | None = None) -> LiveResult:
    if not enabled():
        return LiveResult(False, reason="Swiggy MCP is not connected; using the demo catalogue.")
    veg_only = diet_type in STRICT_VEG or any(d in STRICT_VEG for d in intent.dietary_preferences)
    queries = queries_for(intent, preferred_cuisines)
    avoid = [w.lower() for w in (allergies or []) + (dislikes or []) if w]
    seen, kept = set(), []
    excluded = {"over_cap": 0, "not_veg": 0, "out_of_stock": 0, "avoid_word": 0, "too_slow": 0}
    considered = 0
    try:
        with ThreadPoolExecutor(max_workers=len(queries)) as pool:  # searches run in parallel
            batches = list(pool.map(lambda q: (q, _search(q, veg_only)), queries))
        for q, raws in batches:
            for raw in raws:
                d = normalise(raw, q)
                if d is None or d["id"] in seen:
                    continue
                seen.add(d["id"])
                considered += 1
                if veg_only and not d["veg"]:
                    excluded["not_veg"] += 1
                elif not d["in_stock"]:
                    excluded["out_of_stock"] += 1
                elif cap is not None and d["price"] > cap:
                    excluded["over_cap"] += 1
                elif any(w in d["name"].lower() for w in avoid):
                    excluded["avoid_word"] += 1
                elif minutes_available and d["delivery_minutes"] and d["delivery_minutes"] + EAT_MINUTES > minutes_available:
                    excluded["too_slow"] += 1
                else:
                    kept.append(d)
    except swiggy_mcp.McpUnavailable as exc:
        log.info("Live Swiggy search unavailable: %s", exc)
        return LiveResult(False, queries=queries, reason=f"Swiggy live search unavailable ({exc}); using the demo catalogue.")
    for d in kept:
        d["score"] = _score(d, cap)
        d["why"] = _why(d, cap, minutes_available, veg_only, bool(avoid))
    kept.sort(key=lambda d: d["score"], reverse=True)
    return LiveResult(True, queries=queries, dishes=kept[:limit], considered=considered,
                      excluded={k: v for k, v in excluded.items() if v})


def inr(amount: float) -> str:
    """₹70 for whole rupees, ₹112.50 when Swiggy's price has paise (never rounded differently from the UI)."""
    return f"₹{amount:,.2f}" if amount % 1 else f"₹{amount:,.0f}"


def _score(d: dict, cap: float | None) -> float:
    """Transparent ordering: rating, speed and value. Sponsored results get no boost."""
    rating = (d["rating"] or d["restaurant"]["rating"] or 3.5) / 5
    speed = 1 - min((d["delivery_minutes"] or 45), 60) / 60
    value = 1 - min(d["price"] / cap, 1) if cap else 0.5
    return round(0.5 * rating + 0.3 * speed + 0.2 * value, 3)


def _why(d: dict, cap: float | None, minutes: int | None, veg_only: bool, checked_words: bool) -> list[str]:
    why = []
    if cap is not None:
        why.append(f"{inr(d['price'])}, within your {inr(cap)} limit")
    if d["delivery_minutes"]:
        why.append(f"Delivers in about {d['delivery_minutes']:.0f} min" + (" with time to eat" if minutes else ""))
    r = d["rating"] or d["restaurant"]["rating"]
    if r:
        why.append(f"Rated {r:g} on Swiggy")
    if veg_only:
        why.append("Marked vegetarian by Swiggy")
    if checked_words:
        why.append("Name checked against your allergies and dislikes (ingredients not verified)")
    if d["sponsored"]:
        why.append("Sponsored listing on Swiggy")
    return why
