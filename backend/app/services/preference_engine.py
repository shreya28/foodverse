"""Food DNA: hard constraints and the preference (P) and nutrition (N) components of ranking."""

from dataclasses import dataclass, field

from app.models import FoodItem, FoodPreference
from app.services.intent import CraveIntent

CUISINE_LABELS = {
    "south_indian": "South Indian",
    "north_indian": "North Indian",
    "biryani": "Biryani",
    "chinese": "Chinese",
    "italian": "Italian",
    "fast_food": "Fast food",
    "healthy": "Healthy bowls",
    "desserts": "Desserts",
    "beverages": "Beverages",
    "street_food": "Street food",
}


@dataclass
class DnaView:
    """Food DNA with safe defaults, so new students without onboarding still get results."""

    cuisines: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    diet_type: str = "any"
    allergies: list[str] = field(default_factory=list)
    dislikes: list[str] = field(default_factory=list)
    spice_level: int = 3
    budget_min: int = 60
    budget_max: int = 200
    nutrition_priority: str = "balanced"

    @classmethod
    def from_model(cls, p: FoodPreference | None) -> "DnaView":
        if p is None:
            return cls()
        return cls(
            cuisines=list(p.cuisines), categories=list(p.categories), diet_type=p.diet_type,
            allergies=[a.lower() for a in p.allergies], dislikes=[d.lower() for d in p.dislikes],
            spice_level=p.spice_level, budget_min=p.budget_min, budget_max=p.budget_max,
            nutrition_priority=p.nutrition_priority,
        )


def diet_allows(item: FoodItem, diet: str) -> bool:
    if diet in ("any", "non_veg"):
        return True
    if diet == "vegetarian":
        return item.diet == "veg"
    if diet == "eggetarian":
        return item.diet in ("veg", "egg")
    if diet == "vegan":
        return item.diet == "veg" and "vegan" in item.diet_tags
    if diet == "jain":
        return item.diet == "veg" and "jain" in item.diet_tags
    return True


def hard_constraint_violation(item: FoodItem, dna: DnaView, intent: CraveIntent | None = None) -> str | None:
    """Return why an item must be excluded, or None. Applied before any ranking."""
    if not diet_allows(item, dna.diet_type):
        return "diet"
    if intent:
        for d in intent.dietary_preferences:
            if d != "non_veg" and not diet_allows(item, d):
                return "diet"
    allergens = {a.lower() for a in (item.nutrition.allergens if item.nutrition else [])}
    if allergens & set(dna.allergies):
        return "allergy"
    haystack = " ".join([item.name, item.description, *(item.nutrition.ingredients if item.nutrition else [])]).lower()
    if any(d and d in haystack for d in dna.dislikes):
        return "dislike"
    return None


def preference_score(item: FoodItem, dna: DnaView, intent: CraveIntent, favourite_profile: dict) -> tuple[float, list[str]]:
    reasons: list[str] = []

    # Cuisine
    if intent.cuisines:
        cuisine = 1.0 if item.cuisine in intent.cuisines else 0.15
        if cuisine == 1.0:
            reasons.append(f"{CUISINE_LABELS.get(item.cuisine, item.cuisine)}, as you asked")
    elif dna.cuisines:
        cuisine = 1.0 if item.cuisine in dna.cuisines else 0.4
        if cuisine == 1.0:
            reasons.append(f"One of your Food DNA cuisines ({CUISINE_LABELS.get(item.cuisine, item.cuisine)})")
    else:
        cuisine = 0.6

    # Flavour and spice
    # What the student explicitly asked for leads the reasons list.
    if "mild" in intent.flavours:
        flavour = 1.0 if item.spice_level <= 2 else 0.1
        if item.spice_level <= 2:
            reasons.insert(0, f"Mild, as you asked (spice {item.spice_level}/5)")
    elif "spicy" in intent.flavours:
        flavour = min(1.0, max(0.0, (item.spice_level - 1) / 3))
        if item.spice_level >= 4:
            reasons.insert(0, f"Properly spicy ({item.spice_level}/5)")
        elif item.spice_level == 3:
            reasons.insert(0, "Spicy (3/5)")
    else:
        flavour = 1 - abs(item.spice_level - dna.spice_level) / 4
    other = [f for f in intent.flavours if f not in ("spicy", "mild")]
    if other:
        hit = len(set(other) & set(item.flavour_tags)) / len(other)
        flavour = 0.5 * flavour + 0.5 * hit

    # Category
    if intent.categories:
        category = 1.0 if item.category in intent.categories else 0.3
    elif dna.categories:
        category = 1.0 if item.category in dna.categories else 0.5
    else:
        category = 0.6

    # Keywords (specific dishes)
    keyword = 0.0
    if intent.keywords:
        name = item.name.lower() + " " + item.description.lower()
        keyword = 1.0 if any(k in name for k in intent.keywords) else 0.0

    # Similarity to saved / chosen favourites
    fav_c = favourite_profile.get("cuisines", {})
    fav_cat = favourite_profile.get("categories", {})
    total = sum(fav_c.values()) or 1
    history = 0.4 + 0.6 * (fav_c.get(item.cuisine, 0) / total) + (0.2 if item.category in fav_cat else 0)
    history = min(history, 1.0)
    if intent.similar_to_favourites and fav_c.get(item.cuisine):
        reasons.append("Similar to dishes you have saved")

    w_hist = 0.30 if intent.similar_to_favourites else 0.10
    # An explicitly requested flavour ("spicy", "cheesy") matters more than background preferences.
    w_flav = 0.50 if intent.flavours else 0.30
    base = 0.40 * cuisine + w_flav * flavour + 0.20 * category + w_hist * history
    score = base / (0.60 + w_flav + w_hist)
    if intent.keywords:
        score = 0.7 * score + 0.3 * keyword
    return max(0.0, min(1.0, score)), reasons


def nutrition_score(item: FoodItem, priority: str) -> tuple[float, str | None]:
    n = item.nutrition
    if n is None:
        return 0.5, None
    cal = max(n.calories, 1)
    if priority == "high_protein":
        density = n.protein_g * 4 / cal  # share of calories from protein
        score = min(1.0, density / 0.30)
        return score, (f"{n.protein_g:.0f} g protein" if n.protein_g >= 20 else None)
    if priority == "light":
        cal_s = max(0.0, min(1.0, 1 - (cal - 300) / 600))
        fat_s = max(0.0, min(1.0, 1 - (n.fat_g - 10) / 30))
        score = 0.65 * cal_s + 0.35 * fat_s
        return score, (f"Lighter pick at about {cal} kcal" if cal <= 500 else None)
    if priority == "indulgent":
        return min(1.0, 0.5 + cal / 1600), None
    # balanced
    cal_s = max(0.0, 1 - abs(cal - 550) / 550)
    prot_s = min(1.0, n.protein_g / 25)
    return 0.6 * cal_s + 0.4 * prot_s, None
