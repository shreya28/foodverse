"""The guided tour, built from the real site structure.

Each step names a `data-tour` attribute that exists in the app shell (frontend/src/components/layout/
app-shell.tsx). The module steps follow the navigation order in nav-config.ts, and their text comes
from the site map in Munchi's knowledge base, so the tour and Munchi's answers always agree.
"""

from collections.abc import Callable

from app.munchi import knowledge

# (target, path, title, expression) in the order of the navigation bar.
MODULE_STEPS = [
    ("nav-discover", "/discover", "24/7 Discover", "eating"),
    ("nav-crave-ai", "/crave-ai", "Crave AI", "thinking"),
    ("nav-food-dna", "/food-dna", "Food DNA", "happy"),
    ("nav-pocket", "/pocket", "Pocket", "working"),
    ("nav-nutrilens", "/nutrilens", "NutriLens", "working"),
    ("nav-last-call", "/last-call", "Last Call", "eating"),
    ("nav-experiences", "/experiences", "Experiences", "celebrating"),
]


def steps(shorten: Callable[[str], str]) -> list[dict]:
    out = [
        {"target": "logo", "title": "Welcome to FoodVerse", "expression": "happy",
         "body": "This logo always brings you back Home, where you'll find time-aware picks and the Crave AI ask box."},
        {"target": "search", "title": "Search any dish", "expression": "listening",
         "body": "Type a dish name here, like dosa or biryani, to jump straight into 24/7 Discover."},
        {"target": "demo-clock", "title": "The demo clock", "expression": "thinking",
         "body": shorten(knowledge.read_file("m2_site_map_and_navigation").split("## The demo clock", 1)[-1].strip())
         or "Set a pretend time of day to see what's open then."},
    ]
    for target, path, title, expression in MODULE_STEPS:
        para = knowledge.page_paragraph(path)
        if para:
            out.append({"target": target, "path": path, "title": title, "expression": expression, "body": shorten(para)})
    out += [
        {"target": "account", "title": "Your account", "expression": "listening",
         "body": "Plans & saved, Profile and sign-out live in this menu."},
        {"target": "munchi", "title": "That's me!", "expression": "celebrating",
         "body": "Tap me any time to ask how something works, or to take this tour again. Happy munching! 🍓"},
    ]
    return out
