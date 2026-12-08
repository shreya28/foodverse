"""Optional LLM layer for Crave AI.

The LLM is used for exactly two things:
  1. turning a free-text craving into a validated `CraveIntent` (structured output), and
  2. writing a short explanation of results the ranking engine has *already* chosen.

It never selects dishes and is never given the authority to add prices, nutrition or
availability: the explanation prompt contains only facts from our database and is told to
use nothing else.

Providers are tried in the order of LLM_PROVIDER (e.g. "gemini,groq"). Every reply is validated
against a Pydantic schema; any failure (missing key, rate limit, timeout, refusal, invalid JSON)
moves on to the next provider, and after the last one the caller uses the rule-based engine.

Only the student's message text (and, for explanations, catalogue facts) is sent: no names,
emails, budgets or other account data.
"""

import json
import logging
from collections.abc import Callable
from functools import lru_cache

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.services.intent import CraveIntent

log = logging.getLogger("foodverse.llm")

ANTHROPIC_DEFAULT_MODEL = "claude-opus-5-5"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

LABELS = {"anthropic": "Claude", "gemini": "Google Gemini", "groq": "Groq"}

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
    "Never invent dishes, prices, ratings, nutrition values, offers or opening hours. Never claim a dish "
    "matches something (such as a cuisine) unless its facts show it; if part of the request could not be "
    "met, say so plainly. Call calories and protein estimates. Do not use emoji."
)


class _Explanation(BaseModel):
    text: str


class ProviderError(Exception):
    """A provider answered, but not with something usable. Messages never contain keys."""


def _json_instruction(schema: type[BaseModel]) -> str:
    # Gemini and Groq get the schema in the prompt; the reply is then validated strictly below.
    return (
        "\n\nReply with one JSON object only: no prose, no code fences. It must match this JSON Schema:\n"
        + json.dumps(schema.model_json_schema(), separators=(",", ":"))
    )


def _validate(raw: str, schema: type[BaseModel]) -> BaseModel:
    text = raw.strip()
    if text.startswith("```"):  # tolerate a fenced reply
        text = text.strip("`").strip()
        text = text.removeprefix("json").strip()
    try:
        return schema.model_validate_json(text)
    except ValidationError as exc:
        raise ProviderError(f"reply did not match the schema ({exc.error_count()} errors)") from exc


# ------------------------------------------------------------------ providers


@lru_cache
def _http() -> httpx.Client:
    return httpx.Client(timeout=get_settings().llm_timeout_seconds)


def _gemini(system: str, user: str, schema: type[BaseModel], max_tokens: int) -> BaseModel:
    s = get_settings()
    r = _http().post(
        GEMINI_URL.format(model=s.gemini_model),
        # Key in a header, not the ?key= query string, so it never lands in URLs or logs.
        headers={"x-goog-api-key": s.gemini_api_key or ""},
        json={
            "systemInstruction": {"parts": [{"text": system + _json_instruction(schema)}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "maxOutputTokens": max_tokens,
                "temperature": 0.2,
            },
        },
    )
    if r.status_code != 200:
        raise ProviderError(f"HTTP {r.status_code}")
    try:
        parts = r.json()["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, TypeError, ValueError) as exc:  # e.g. blocked: no candidates
        raise ProviderError("no content in the reply") from exc
    return _validate("".join(p.get("text", "") for p in parts), schema)


def _groq(system: str, user: str, schema: type[BaseModel], max_tokens: int) -> BaseModel:
    s = get_settings()
    r = _http().post(
        GROQ_URL,
        headers={"Authorization": f"Bearer {s.groq_api_key}"},
        json={
            "model": s.groq_model,
            "messages": [
                {"role": "system", "content": system + _json_instruction(schema)},
                {"role": "user", "content": user},
            ],
            "response_format": {"type": "json_object"},
            "max_tokens": max_tokens,
            "temperature": 0.2,
        },
    )
    if r.status_code != 200:
        raise ProviderError(f"HTTP {r.status_code}")
    try:
        content = r.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ProviderError("no content in the reply") from exc
    return _validate(content or "", schema)


@lru_cache
def _anthropic_client():
    import anthropic

    s = get_settings()
    return anthropic.Anthropic(api_key=s.llm_api_key, timeout=s.llm_timeout_seconds, max_retries=1)


def _anthropic(system: str, user: str, schema: type[BaseModel], max_tokens: int) -> BaseModel:
    s = get_settings()
    response = _anthropic_client().messages.parse(
        model=s.llm_model or ANTHROPIC_DEFAULT_MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": "low"},
        output_format=schema,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise ProviderError("declined or empty")
    return response.parsed_output


PROVIDERS: dict[str, Callable[[str, str, type[BaseModel], int], BaseModel]] = {
    "gemini": _gemini,
    "groq": _groq,
    "anthropic": _anthropic,
}


def _parse(system: str, user: str, schema: type[BaseModel], max_tokens: int = 1500):
    for name in get_settings().llm_chain:
        try:
            return PROVIDERS[name](system, user, schema, max_tokens)
        except ProviderError as exc:
            log.warning("LLM provider %s failed (%s); trying the next option", name, exc)
        except Exception as exc:  # network, timeout, SDK errors: log the type only
            log.warning("LLM provider %s failed (%s); trying the next option", name, type(exc).__name__)
    return None


def extract_intent(message: str) -> CraveIntent | None:
    return _parse(_INTENT_SYSTEM, message, CraveIntent)


def explain(message: str, facts: list[dict], context: dict) -> str | None:
    payload = json.dumps({"student_request": message, "context": context, "chosen_dishes": facts}, ensure_ascii=False)
    result = _parse(_EXPLAIN_SYSTEM, payload, _Explanation, max_tokens=1000)
    return result.text.strip() if result else None


def status() -> dict:
    chain = get_settings().llm_chain
    if not chain:
        return {"enabled": False, "provider": "rule_based", "notice": None}
    names = [LABELS[p] for p in chain]
    notice = f"What you type in Crave AI is sent to {' or '.join(names)} to understand it."
    if "gemini" in chain:
        notice += " On Google's free tier, Google may use it to improve its products."
    notice += " Please don't include personal details."
    return {"enabled": True, "provider": " → ".join(names), "notice": notice}
