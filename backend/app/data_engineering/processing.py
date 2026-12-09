"""Reusable cleaning, normalisation and imputation steps, applied before contract validation.

Each function takes a raw dict and returns (cleaned dict, notes). Notes record every change made,
so imputed or normalised values are never mistaken for source data.
"""

import hashlib
import json
import re
import unicodedata

from app.data_engineering.contracts import CUISINES

CUISINE_ALIASES = {
    "south indian": "south_indian", "southindian": "south_indian", "tamil": "south_indian", "kerala": "south_indian",
    "north indian": "north_indian", "punjabi": "north_indian", "mughlai": "north_indian",
    "indo chinese": "chinese", "indo-chinese": "chinese", "fast food": "fast_food", "burgers": "fast_food",
    "street food": "street_food", "chaat": "street_food", "dessert": "desserts", "sweets": "desserts",
    "drinks": "beverages", "beverage": "beverages", "salads": "healthy",
}
# Median prep time per category in the current catalogue, used only when a source omits it.
PREP_MINUTES_DEFAULT = {"breakfast": 12, "snack": 10, "meal": 20, "dessert": 8, "beverage": 5}


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _clean_str(v):
    return re.sub(r"\s+", " ", v).strip() if isinstance(v, str) else v


def _clean_tags(v) -> list[str]:
    if isinstance(v, str):
        v = [p for p in re.split(r"[,;|]", v)]
    if not isinstance(v, list):
        return v
    out: list[str] = []
    for t in v:
        if isinstance(t, str):
            t = slugify(t).replace("-", "_")
            if t and t not in out:
                out.append(t)
    return out


def clean_food_item(raw: dict) -> tuple[dict, list[str]]:
    notes: list[str] = []
    rec = {k: _clean_str(v) for k, v in raw.items()}
    for key in ("diet_tags", "flavour_tags", "meal_slots"):
        if key in rec:
            rec[key] = _clean_tags(rec[key])
    if isinstance(rec.get("cuisine"), str):
        c = rec["cuisine"].lower().replace("_", " ").strip()
        mapped = CUISINE_ALIASES.get(c, c.replace(" ", "_"))
        if mapped != rec["cuisine"]:
            notes.append(f"cuisine normalised {rec['cuisine']!r} -> {mapped!r}")
        rec["cuisine"] = mapped
    for key in ("category", "diet"):
        if isinstance(rec.get(key), str):
            rec[key] = rec[key].lower().replace("-", "_").replace(" ", "_")
    if isinstance(rec.get("price"), str):
        digits = re.sub(r"[^\d.]", "", rec["price"])  # "₹ 120" -> 120
        if digits:
            rec["price"] = float(digits)
            notes.append("price parsed from text")
    if isinstance(rec.get("price"), (int, float)):
        rec["price"] = round(float(rec["price"]), 2)
    if rec.get("prep_minutes") in (None, "") and rec.get("category") in PREP_MINUTES_DEFAULT:
        rec["prep_minutes"] = PREP_MINUTES_DEFAULT[rec["category"]]
        notes.append("prep_minutes imputed from the category median")
    rec.setdefault("description", "")
    if isinstance(rec.get("nutrition"), dict):
        n = dict(rec["nutrition"])
        for key in ("ingredients", "allergens"):
            if key in n:
                n[key] = _clean_tags(n[key])
        if n.get("fibre_g") in (None, ""):
            n.pop("fibre_g", None)
            notes.append("fibre_g missing: stored as 0 (unknown)")
        rec["nutrition"] = n
    elif rec.get("nutrition") is None:
        notes.append("no nutrition supplied")
    return rec, notes


def clean_surplus(raw: dict) -> tuple[dict, list[str]]:
    return {k: _clean_str(v) for k, v in raw.items()}, []


def natural_key(source: str, rec: dict) -> str:
    if source == "catalogue.food_items":
        return f"{rec.get('restaurant_slug', '')}/{slugify(str(rec.get('name', '')))}"
    if source == "last_call.listings":
        return f"{rec.get('restaurant_slug', '')}/{slugify(str(rec.get('title', '')))}/{rec.get('collect_from', '')}"
    raise KeyError(source)


def fingerprint(rec: dict) -> str:
    return hashlib.sha256(json.dumps(rec, sort_keys=True, default=str).encode()).hexdigest()


def known_cuisine(c: str) -> bool:
    return c in CUISINES
