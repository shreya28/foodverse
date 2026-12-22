"""LLM providers for Munchi: one interface over Gemini, xAI Grok, OpenRouter, Groq and local Ollama.

Each adapter offers the same three operations:
  * complete_json(system, messages, schema): one structured reply, validated against a Pydantic schema
  * stream(system, messages): the reply as text chunks, as the provider produces them
  * health(): a cheap reachability check that sends no conversation content

Gemini has its own wire format. xAI, OpenRouter, Groq and Ollama all speak the OpenAI chat-completions
format, so one adapter serves them with per-provider settings. Capabilities differ: Ollama may not
report token usage while streaming, and structured output is requested as a JSON object and then
validated here rather than trusted.

Providers are tried in priority order (an admin override stored in the database, else
MUNCHI_PROVIDERS). A provider is skipped when it has no key (Ollama: no OLLAMA_BASE_URL) or is cooling
down after a rate limit or server error. A stream that fails before its first chunk falls through to
the next provider; once text has reached the student it cannot be swapped, so a mid-stream failure
ends the reply with a short note.

API keys are read from settings on the server only, sent in headers (never in URLs), and never logged.
Every call records provider, model, tokens, latency and an estimated cost in llm_calls: never the text.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings

log = logging.getLogger("foodverse.munchi.llm")

COOLDOWN_SECONDS = {"rate_limited": 60.0, "server_error": 30.0}
_cooldown_until: dict[str, float] = {}


class ProviderError(Exception):
    """The provider could not give a usable reply. Messages never contain keys or content."""

    def __init__(self, message: str, kind: str = "error"):
        super().__init__(message)
        self.kind = kind


class MidStreamError(Exception):
    """A provider failed after part of the reply was already sent."""


@dataclass
class Usage:
    model: str = ""
    input_tokens: int | None = None
    output_tokens: int | None = None


Message = dict  # {"role": "user" | "assistant", "content": str}


@lru_cache
def _client() -> httpx.Client:
    s = get_settings()
    return httpx.Client(timeout=httpx.Timeout(s.munchi_timeout_seconds, connect=5.0))


def _check(r: httpx.Response) -> None:
    if r.status_code == 429:
        raise ProviderError("HTTP 429", "rate_limited")
    if r.status_code >= 500:
        raise ProviderError(f"HTTP {r.status_code}", "server_error")
    if r.status_code != 200:
        raise ProviderError(f"HTTP {r.status_code}")


def _validate(raw: str, schema: type[BaseModel]) -> BaseModel:
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`").strip().removeprefix("json").strip()
    try:
        return schema.model_validate_json(text)
    except ValidationError as exc:
        raise ProviderError(f"reply did not match the schema ({exc.error_count()} errors)") from exc


def _json_instruction(schema: type[BaseModel]) -> str:
    return ("\n\nReply with one JSON object only: no prose, no code fences. It must match this JSON Schema:\n"
            + json.dumps(schema.model_json_schema(), separators=(",", ":")))


# ------------------------------------------------------------------ adapters


class Adapter:
    name = ""
    label = ""

    def configured(self, s: Settings) -> bool:
        raise NotImplementedError

    def model(self, s: Settings) -> str:
        raise NotImplementedError

    def complete_json(self, system: str, messages: list[Message], schema: type[BaseModel], max_tokens: int,
                      usage: Usage) -> BaseModel:
        raise NotImplementedError

    def stream(self, system: str, messages: list[Message], max_tokens: int, usage: Usage) -> Iterator[str]:
        raise NotImplementedError

    def health(self) -> None:
        raise NotImplementedError


class Gemini(Adapter):
    name, label = "gemini", "Google Gemini"
    BASE = "https://generativelanguage.googleapis.com/v1beta/models/{model}"

    def configured(self, s):
        return bool(s.gemini_api_key)

    def model(self, s):
        return s.gemini_model

    def _headers(self):
        # Key in a header, not the ?key= query string, so it never lands in URLs or logs.
        return {"x-goog-api-key": get_settings().gemini_api_key or ""}

    @staticmethod
    def _contents(messages):
        return [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]} for m in messages]

    @staticmethod
    def _usage(body: dict, usage: Usage):
        meta = body.get("usageMetadata") or {}
        if meta:
            usage.input_tokens = meta.get("promptTokenCount", usage.input_tokens)
            usage.output_tokens = meta.get("candidatesTokenCount", usage.output_tokens)

    def complete_json(self, system, messages, schema, max_tokens, usage):
        s = get_settings()
        usage.model = s.gemini_model
        r = _client().post(self.BASE.format(model=s.gemini_model) + ":generateContent", headers=self._headers(), json={
            "systemInstruction": {"parts": [{"text": system + _json_instruction(schema)}]},
            "contents": self._contents(messages),
            "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": max_tokens, "temperature": 0.2},
        })
        _check(r)
        body = r.json()
        self._usage(body, usage)
        try:
            parts = body["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("no content in the reply") from exc
        return _validate("".join(p.get("text", "") for p in parts), schema)

    def stream(self, system, messages, max_tokens, usage):
        s = get_settings()
        usage.model = s.gemini_model
        with _client().stream("POST", self.BASE.format(model=s.gemini_model) + ":streamGenerateContent",
                              params={"alt": "sse"}, headers=self._headers(), json={
                                  "systemInstruction": {"parts": [{"text": system}]},
                                  "contents": self._contents(messages),
                                  "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.7},
                              }) as r:
            _check(r)
            for line in r.iter_lines():
                if not line.startswith("data:"):
                    continue
                try:
                    body = json.loads(line[5:].strip())
                except ValueError:
                    continue
                self._usage(body, usage)
                for cand in body.get("candidates") or []:
                    for part in (cand.get("content") or {}).get("parts") or []:
                        if part.get("text"):
                            yield part["text"]

    def health(self):
        s = get_settings()
        r = _client().get(self.BASE.format(model=s.gemini_model), headers=self._headers(), timeout=6.0)
        _check(r)


class OpenAICompatible(Adapter):
    """Chat-completions API as offered by xAI, OpenRouter, Groq and Ollama."""

    def __init__(self, name: str, label: str, base_url: str | None, key_attr: str | None, model_attr: str,
                 base_attr: str | None = None, json_mode: bool = True):
        self.name, self.label = name, label
        self._base, self._key_attr, self._model_attr, self._base_attr = base_url, key_attr, model_attr, base_attr
        self._json_mode = json_mode

    def base(self, s) -> str:
        if self._base_attr:
            return (getattr(s, self._base_attr) or "").rstrip("/") + "/v1"
        return self._base or ""

    def configured(self, s):
        if self._base_attr:
            return bool(getattr(s, self._base_attr))
        return bool(getattr(s, self._key_attr or "", None))

    def model(self, s):
        return getattr(s, self._model_attr)

    def _headers(self, s) -> dict:
        h = {}
        if self._key_attr:
            h["Authorization"] = f"Bearer {getattr(s, self._key_attr) or ''}"
        if self.name == "openrouter":
            h["X-Title"] = "FoodVerse"
        return h

    @staticmethod
    def _messages(system, messages):
        return [{"role": "system", "content": system}] + [{"role": m["role"], "content": m["content"]} for m in messages]

    @staticmethod
    def _usage(body: dict, usage: Usage):
        u = body.get("usage") or {}
        if u:
            usage.input_tokens = u.get("prompt_tokens", usage.input_tokens)
            usage.output_tokens = u.get("completion_tokens", usage.output_tokens)
        if body.get("model"):
            usage.model = str(body["model"])

    def complete_json(self, system, messages, schema, max_tokens, usage):
        s = get_settings()
        usage.model = self.model(s)
        payload = {"model": self.model(s), "messages": self._messages(system + _json_instruction(schema), messages),
                   "max_tokens": max_tokens, "temperature": 0.2}
        if self._json_mode:
            payload["response_format"] = {"type": "json_object"}
        r = _client().post(self.base(s) + "/chat/completions", headers=self._headers(s), json=payload)
        _check(r)
        body = r.json()
        self._usage(body, usage)
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("no content in the reply") from exc
        return _validate(content or "", schema)

    def stream(self, system, messages, max_tokens, usage):
        s = get_settings()
        usage.model = self.model(s)
        payload = {"model": self.model(s), "messages": self._messages(system, messages), "max_tokens": max_tokens,
                   "temperature": 0.7, "stream": True}
        if self.name != "ollama":
            payload["stream_options"] = {"include_usage": True}
        with _client().stream("POST", self.base(s) + "/chat/completions", headers=self._headers(s), json=payload) as r:
            _check(r)
            for line in r.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    body = json.loads(data)
                except ValueError:
                    continue
                self._usage(body, usage)
                for choice in body.get("choices") or []:
                    text = (choice.get("delta") or {}).get("content")
                    if text:
                        yield text

    def health(self):
        s = get_settings()
        r = _client().get(self.base(s) + "/models", headers=self._headers(s), timeout=6.0)
        _check(r)


ADAPTERS: dict[str, Adapter] = {a.name: a for a in (
    Gemini(),
    OpenAICompatible("xai", "xAI Grok", "https://api.x.ai/v1", "xai_api_key", "xai_model"),
    OpenAICompatible("openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "openrouter_api_key", "openrouter_model"),
    OpenAICompatible("groq", "Groq", "https://api.groq.com/openai/v1", "groq_api_key", "groq_model"),
    OpenAICompatible("ollama", "Ollama (local)", None, None, "ollama_model", base_attr="ollama_base_url"),
)}


# ------------------------------------------------------------------ priority, cooldown, logging


def priority(override: list[str] | None = None) -> list[str]:
    """The configured order (admin override first), known providers only, without duplicates."""
    raw = override if override else get_settings().munchi_providers.split(",")
    out: list[str] = []
    for p in (x.strip().lower() for x in raw):
        if p in ADAPTERS and p not in out:
            out.append(p)
    return out


def chain(override: list[str] | None = None) -> list[str]:
    """Providers to try now: configured, in priority order, not cooling down."""
    s, now = get_settings(), time.monotonic()
    return [p for p in priority(override) if ADAPTERS[p].configured(s) and _cooldown_until.get(p, 0) <= now]


def _note_failure(name: str, exc: Exception) -> None:
    kind = getattr(exc, "kind", "")
    if kind in COOLDOWN_SECONDS:
        _cooldown_until[name] = time.monotonic() + COOLDOWN_SECONDS[kind]


def reset_cooldowns() -> None:
    _cooldown_until.clear()


def record(provider: str, usage: Usage, prompt: str, version: int, ok: bool, error: str, started: float) -> None:
    """Store call metadata (never the prompt or reply). Failures here never break a request."""
    try:
        from app.core import database
        from app.models import LlmCall

        prices = json.loads(get_settings().llm_prices or "{}").get(provider) or [0, 0]
        cost = ((usage.input_tokens or 0) * prices[0] + (usage.output_tokens or 0) * prices[1]) / 1_000_000
        db = database.SessionLocal()
        try:
            db.add(LlmCall(provider=provider, model=(usage.model or "")[:80], prompt=prompt[:40], prompt_version=version,
                           ok=ok, error=error[:120], latency_ms=int((time.perf_counter() - started) * 1000),
                           input_tokens=usage.input_tokens, output_tokens=usage.output_tokens, est_cost_usd=cost))
            db.commit()
        finally:
            db.close()
    except Exception as exc:
        log.warning("could not record Munchi LLM call metadata (%s)", type(exc).__name__)


def _reason(exc: Exception) -> str:
    return str(exc) if isinstance(exc, ProviderError) else type(exc).__name__


# ------------------------------------------------------------------ public operations


def complete_json(system: str, messages: list[Message], schema: type[BaseModel], *, prompt: str, version: int,
                  max_tokens: int = 800, override: list[str] | None = None) -> tuple[BaseModel | None, str | None]:
    """First valid structured reply along the chain: (result, provider), or (None, None)."""
    for name in chain(override):
        usage, started = Usage(), time.perf_counter()
        try:
            result = ADAPTERS[name].complete_json(system, messages, schema, max_tokens, usage)
            record(name, usage, prompt, version, True, "", started)
            return result, name
        except Exception as exc:  # provider, network, timeout, schema: try the next one
            _note_failure(name, exc)
            log.warning("Munchi provider %s failed (%s); trying the next one", name, _reason(exc))
            record(name, usage, prompt, version, False, _reason(exc), started)
    return None, None


def stream(system: str, messages: list[Message], *, prompt: str, version: int, max_tokens: int = 1200,
           override: list[str] | None = None) -> Iterator[tuple[str, str]]:
    """Yield ("provider", name) once a provider starts answering, then ("text", chunk) pieces.

    Raises ProviderError("no provider") if none produced any text; MidStreamError if one failed part-way.
    """
    for name in chain(override):
        usage, started, sent = Usage(), time.perf_counter(), False
        try:
            for piece in ADAPTERS[name].stream(system, messages, max_tokens, usage):
                if not sent:
                    sent = True
                    yield "provider", name
                yield "text", piece
            if not sent:
                raise ProviderError("empty reply")
            record(name, usage, prompt, version, True, "", started)
            return
        except GeneratorExit:  # the student closed the connection
            record(name, usage, prompt, version, True, "client closed", started)
            raise
        except Exception as exc:
            _note_failure(name, exc)
            record(name, usage, prompt, version, False, _reason(exc), started)
            if sent:
                log.warning("Munchi provider %s failed mid-reply (%s)", name, _reason(exc))
                raise MidStreamError(name) from exc
            log.warning("Munchi provider %s failed (%s); trying the next one", name, _reason(exc))
    raise ProviderError("no provider available")


def health(override: list[str] | None = None) -> list[dict]:
    """Reachability of every known provider, in priority order. Sends no conversation content."""
    s, now, out = get_settings(), time.monotonic(), []
    for name in priority(override) + [p for p in ADAPTERS if p not in priority(override)]:
        a = ADAPTERS[name]
        row = {"name": name, "label": a.label, "model": a.model(s), "configured": a.configured(s),
               "in_priority": name in priority(override), "cooling_down": _cooldown_until.get(name, 0) > now,
               "ok": None, "latency_ms": None, "error": ""}
        if row["configured"]:
            started = time.perf_counter()
            try:
                a.health()
                row["ok"] = True
            except Exception as exc:
                row["ok"], row["error"] = False, _reason(exc)[:80]
            row["latency_ms"] = int((time.perf_counter() - started) * 1000)
        out.append(row)
    return out
