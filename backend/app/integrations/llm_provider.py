"""Optional LLM layer for Crave AI.

The LLM is used for exactly two things:
  1. turning a free-text craving into a validated `CraveIntent` (structured output), and
  2. writing a short explanation of results the ranking engine has *already* chosen.

It never selects dishes and is never given the authority to add prices, nutrition or
availability: the explanation prompt contains only facts from our database and is told to
use nothing else. Any failure (no key, timeout, refusal, invalid output) returns None and
the caller uses the deterministic rule-based path.
"""

import json
import logging
from functools import lru_cache

from pydantic import BaseModel

from app.core.config import get_settings
from app.services.intent import CraveIntent

log = logging.getLogger("foodverse.llm")

DEFAULT_MODEL = "claude-opus-5-5"

_INTENT_SYSTEM = (
    "You convert a university student's food craving into structured search filters for a food app "
    "in Chennai, India. Only fill a field when the message supports it. Prices are in Indian rupees. "
    "Cuisine keys: south_indian, north_indian, biryani, chinese, italian, fast_food, healthy, desserts, "
    "beverages, street_food. Flavours: spicy, mild, tangy, cheesy, sweet, crispy, comfort. Categories: meal, "
    "snack, dessert, beverage, breakfast. Dietary: vegetarian, vegan, jain, eggetarian, non_veg. "
    "nutrition_priority: light (healthy / not too unhealthy), balanced, high_protein, indulgent. "
    "availability is open_now when they want food now, tonight or late at night. Set use_remaining_budget "
    "when they say how much money they have left."
)

_EXPLAIN_SYSTEM = (
    "You are Crave AI inside a student food app. Write 2-3 warm, concise sentences in Indian English "
    "explaining why the listed dishes fit the request. Use ONLY the facts in the JSON you are given. "
    "Never invent dishes, prices, ratings, nutrition values, offers or opening hours. Do not use emoji."
)


class _Explanation(BaseModel):
    text: str


@lru_cache
def _client():
    import anthropic

    s = get_settings()
    return anthropic.Anthropic(api_key=s.llm_api_key, timeout=s.llm_timeout_seconds, max_retries=1)


def _model() -> str:
    return get_settings().llm_model or DEFAULT_MODEL


def _parse(system: str, user: str, schema: type[BaseModel], max_tokens: int = 2000):
    s = get_settings()
    if not s.llm_enabled or s.llm_provider != "anthropic":
        return None
    try:
        response = _client().messages.parse(
            model=_model(),
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": "low"},
            output_format=schema,
        )
        if response.stop_reason == "refusal":
            log.info("LLM declined the request; using the rule-based engine")
            return None
        return response.parsed_output
    except Exception as exc:  # network, auth, validation: all fall back to rules
        log.warning("LLM call failed (%s); using the rule-based engine", type(exc).__name__)
        return None


def extract_intent(message: str) -> CraveIntent | None:
    return _parse(_INTENT_SYSTEM, message, CraveIntent)


def explain(message: str, facts: list[dict], context: dict) -> str | None:
    payload = json.dumps({"student_request": message, "context": context, "chosen_dishes": facts}, ensure_ascii=False)
    result = _parse(_EXPLAIN_SYSTEM, payload, _Explanation, max_tokens=1500)
    return result.text.strip() if result else None


def status() -> dict:
    s = get_settings()
    return {"enabled": s.llm_enabled, "provider": s.llm_provider if s.llm_enabled else "rule_based"}
