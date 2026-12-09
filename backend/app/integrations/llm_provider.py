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
import time
from collections.abc import Callable
from contextvars import ContextVar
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


# Prompt registry: every call records which prompt and version produced it (bump on any wording change).
PROMPTS: dict[str, tuple[int, str]] = {
    "crave_intent": (2, _INTENT_SYSTEM),
    "crave_explain": (3, _EXPLAIN_SYSTEM),
}


def register_prompt(name: str, version: int, text: str) -> None:
    PROMPTS[name] = (version, text)


# Token usage of the provider call in progress (set by each provider, read by _parse).
_usage: ContextVar[dict] = ContextVar("llm_usage", default={})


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
        meta = r.json().get("usageMetadata") or {}
        _usage.set({"in": meta.get("promptTokenCount"), "out": meta.get("candidatesTokenCount"), "model": s.gemini_model})
    except (ValueError, AttributeError):
        pass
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
        u = r.json().get("usage") or {}
        _usage.set({"in": u.get("prompt_tokens"), "out": u.get("completion_tokens"), "model": s.groq_model})
    except (ValueError, AttributeError):
        pass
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
    _usage.set({"in": response.usage.input_tokens, "out": response.usage.output_tokens, "model": response.model})
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise ProviderError("declined or empty")
    return response.parsed_output


PROVIDERS: dict[str, Callable[[str, str, type[BaseModel], int], BaseModel]] = {
    "gemini": _gemini,
    "groq": _groq,
    "anthropic": _anthropic,
}


def _record(provider: str, prompt: str, ok: bool, error: str, started: float) -> None:
    """Store call metadata (never the prompt or reply). Failures here must never break a request."""
    try:
        from app.core import database
        from app.models import LlmCall

        u = _usage.get()
        prices = json.loads(get_settings().llm_prices or "{}").get(provider) or [0, 0]
        cost = ((u.get("in") or 0) * prices[0] + (u.get("out") or 0) * prices[1]) / 1_000_000
        db = database.SessionLocal()
        try:
            db.add(LlmCall(
                provider=provider, model=str(u.get("model") or "")[:80], prompt=prompt, prompt_version=PROMPTS[prompt][0],
                ok=ok, error=error[:120], latency_ms=int((time.perf_counter() - started) * 1000),
                input_tokens=u.get("in"), output_tokens=u.get("out"), est_cost_usd=cost,
            ))
            db.commit()
        finally:
            db.close()
    except Exception as exc:
        log.warning("could not record LLM call metadata (%s)", type(exc).__name__)


def _parse(system: str, user: str, schema: type[BaseModel], max_tokens: int = 1500, prompt: str | None = None):
    for name in get_settings().llm_chain:
        _usage.set({})
        started = time.perf_counter()
        try:
            result = PROVIDERS[name](system, user, schema, max_tokens)
            if prompt:
                _record(name, prompt, True, "", started)
            return result
        except ProviderError as exc:
            log.warning("LLM provider %s failed (%s); trying the next option", name, exc)
            if prompt:
                _record(name, prompt, False, str(exc), started)
        except Exception as exc:  # network, timeout, SDK errors: log the type only
            log.warning("LLM provider %s failed (%s); trying the next option", name, type(exc).__name__)
            if prompt:
                _record(name, prompt, False, type(exc).__name__, started)
    return None


def generate(prompt: str, user: str, schema: type[BaseModel], max_tokens: int = 1500) -> BaseModel | None:
    """Structured output from a registered, versioned prompt; None when every provider fails."""
    return _parse(PROMPTS[prompt][1], user, schema, max_tokens, prompt=prompt)


def extract_intent(message: str) -> CraveIntent | None:
    return generate("crave_intent", message, CraveIntent)


def explain(message: str, facts: list[dict], context: dict) -> str | None:
    payload = json.dumps({"student_request": message, "context": context, "chosen_dishes": facts}, ensure_ascii=False)
    result = generate("crave_explain", payload, _Explanation, max_tokens=1000)
    return result.text.strip() if result else None


def status() -> dict:
    chain = get_settings().llm_chain
    if not chain:
        return {"enabled": False, "provider": "rule_based", "notice": None}
    names = [LABELS[p] for p in chain]
    notice = f"Messages go to {' or '.join(names)} to be understood"
    notice += "; Google's free tier may use them to improve its products." if "gemini" in chain else "."
    notice += " Don't share personal details."
    return {"enabled": True, "provider": " → ".join(names), "notice": notice}
