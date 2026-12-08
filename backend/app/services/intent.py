"""Structured intent for Crave AI.

`CraveIntent` is the single contract between the language layer (LLM or rules) and the
ranking engine. The rule-based parser below is deterministic and always available.
"""

import re
from typing import Literal

from pydantic import BaseModel, Field

CUISINES = {
    "south_indian": ["south indian", "dosa", "idli", "vada", "uttapam", "pongal", "sambar", "chettinad", "parotta", "kothu"],
    "north_indian": ["north indian", "paneer", "butter chicken", "naan", "roti", "dal makhani", "chole", "rajma", "tikka"],
    "biryani": ["biryani", "pulao"],
    "chinese": ["chinese", "noodles", "fried rice", "manchurian", "chilli chicken", "schezwan", "momo", "momos"],
    "italian": ["italian", "pasta", "pizza", "lasagna", "penne", "spaghetti"],
    "fast_food": ["burger", "fries", "fast food", "sandwich", "wrap", "shawarma", "roll"],
    "healthy": ["salad", "bowl", "quinoa", "smoothie"],
    "desserts": ["dessert", "sweet", "ice cream", "cake", "brownie", "kulfi"],
    "beverages": ["coffee", "tea", "chai", "juice", "shake", "lassi"],
    "street_food": ["street food", "chaat", "pani puri", "pav bhaji", "vada pav", "bhel"],
}
FLAVOURS = {
    "spicy": ["spicy", "spice", "hot", "fiery", "chilli", "chili", "masala", "teekha", "kaaram"],
    "mild": ["mild", "not spicy", "less spicy", "non spicy", "bland"],
    "tangy": ["tangy", "sour", "zesty"],
    "cheesy": ["cheesy", "cheese"],
    "sweet": ["sweet"],
    "crispy": ["crispy", "crunchy", "fried"],
    "comfort": ["comfort", "homely", "home style", "ghar ka"],
}
CATEGORIES = {
    "meal": ["meal", "thali", "combo", "dinner", "lunch", "proper food"],
    "snack": ["snack", "light bite", "munchies", "something small"],
    "dessert": ["dessert", "sweet tooth"],
    "beverage": ["drink", "beverage", "coffee", "chai", "shake"],
    "breakfast": ["breakfast", "tiffin"],
}

NutritionPriority = Literal["light", "balanced", "high_protein", "indulgent"]


class CraveIntent(BaseModel):
    cuisines: list[str] = Field(default_factory=list, description="Cuisine keys, e.g. south_indian, chinese")
    flavours: list[str] = Field(default_factory=list, description="spicy, mild, tangy, cheesy, sweet, crispy, comfort")
    categories: list[str] = Field(default_factory=list, description="meal, snack, dessert, beverage, breakfast")
    max_price: int | None = Field(default=None, description="Hard price ceiling in INR, if the student stated one")
    dietary_preferences: list[str] = Field(default_factory=list, description="vegetarian, vegan, jain, eggetarian, non_veg")
    nutrition_priority: NutritionPriority | None = None
    availability: Literal["open_now", "any"] = "any"
    similar_to_favourites: bool = False
    use_remaining_budget: bool = Field(default=False, description="True when the student says how much money they have left")
    keywords: list[str] = Field(default_factory=list, description="Specific dish words to look for")

    def summary_chips(self) -> list[str]:
        chips = [c.replace("_", " ").title() for c in self.cuisines]
        chips += [f.title() for f in self.flavours]
        if self.max_price:
            chips.append(f"Under ₹{self.max_price}")
        chips += [d.replace("_", " ").title() for d in self.dietary_preferences]
        if self.nutrition_priority:
            chips.append({"light": "Lighter choice", "balanced": "Balanced", "high_protein": "High protein", "indulgent": "Indulgent"}[self.nutrition_priority])
        if self.availability == "open_now":
            chips.append("Open now")
        if self.similar_to_favourites:
            chips.append("Like my favourites")
        return chips


_PRICE_PATTERNS = [
    r"(?:under|below|less than|within|max(?:imum)?|upto|up to|<)\s*(?:rs\.?|inr|₹)?\s*(\d{2,5})",
    r"(?:rs\.?|inr|₹)\s*(\d{2,5})\s*(?:max|or less|budget)?",
    r"(\d{2,5})\s*(?:rs|rupees|bucks|inr)",
]
_LEFT_PATTERN = r"(?:only\s*)?(?:rs\.?|inr|₹)?\s*(\d{2,5})\s*(?:rs|rupees|bucks)?\s*(?:left|remaining)"


def _has(text: str, words: list[str]) -> bool:
    return any(re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", text) for w in words)


def parse_rule_based(message: str) -> CraveIntent:
    text = " " + message.lower().replace(",", " ") + " "
    intent = CraveIntent()

    left = re.search(_LEFT_PATTERN, text)
    if left:
        intent.max_price = int(left.group(1))
        intent.use_remaining_budget = True
    else:
        for pat in _PRICE_PATTERNS:
            m = re.search(pat, text)
            if m:
                intent.max_price = int(m.group(1))
                break

    for key, words in CUISINES.items():
        if _has(text, words):
            intent.cuisines.append(key)
            intent.keywords += [w for w in words if _has(text, [w]) and w not in key.replace("_", " ")]
    # "not spicy" must win over "spicy"
    if _has(text, FLAVOURS["mild"]):
        intent.flavours.append("mild")
    for key, words in FLAVOURS.items():
        if key != "mild" and key not in intent.flavours and _has(text, words):
            if key == "spicy" and "mild" in intent.flavours:
                continue
            intent.flavours.append(key)
    for key, words in CATEGORIES.items():
        if _has(text, words):
            intent.categories.append(key)

    if _has(text, ["vegan", "plant based"]):
        intent.dietary_preferences.append("vegan")
    elif _has(text, ["jain"]):
        intent.dietary_preferences.append("jain")
    elif _has(text, ["veg", "vegetarian", "pure veg"]) and not _has(text, ["non veg", "non-veg", "nonveg"]):
        intent.dietary_preferences.append("vegetarian")
    if _has(text, ["egg", "eggs", "omelette"]):
        intent.dietary_preferences.append("eggetarian")
    if _has(text, ["non veg", "non-veg", "nonveg", "chicken", "mutton", "fish", "meat"]):
        intent.dietary_preferences.append("non_veg")

    if _has(text, ["protein", "high protein", "gym", "workout", "gains", "muscle"]):
        intent.nutrition_priority = "high_protein"
    elif _has(text, ["healthy", "light", "not too unhealthy", "low calorie", "low-cal", "diet", "not heavy", "guilt free"]):
        intent.nutrition_priority = "light"
    elif _has(text, ["cheat meal", "indulgent", "treat myself", "heavy", "loaded"]):
        intent.nutrition_priority = "indulgent"
    elif _has(text, ["balanced", "wholesome", "filling"]):
        intent.nutrition_priority = "balanced"

    if _has(text, ["right now", "available now", "open now", "now", "tonight", "late night", "midnight", "asap", "immediately"]):
        intent.availability = "open_now"
    if _has(text, ["similar", "favourite", "favorite", "usual", "like last time", "my type"]):
        intent.similar_to_favourites = True

    intent.keywords = sorted(set(intent.keywords))[:6]
    return intent
