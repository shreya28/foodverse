"""LLM provider chain: Gemini -> Groq -> rule-based. No network: httpx is mocked."""

import json

import httpx
import pytest

from app.core.config import Settings, get_settings
from app.integrations import llm_provider

INTENT = {"cuisines": ["south_indian"], "flavours": ["spicy"], "max_price": 150, "availability": "open_now"}


def _settings(**kw) -> Settings:
    base = {"llm_provider": "gemini,groq", "gemini_api_key": "test-gemini", "groq_api_key": "test-groq"}
    return get_settings().model_copy(update={**base, **kw})


def _gemini_ok(payload: dict) -> httpx.Response:
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]})


def _groq_ok(payload: dict) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(payload)}}]})


@pytest.fixture
def wire(monkeypatch):
    """Install fake settings and a mock transport; returns the list of captured requests."""

    def install(settings: Settings, handler):
        seen: list[httpx.Request] = []

        def record(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return handler(request)

        monkeypatch.setattr(llm_provider, "get_settings", lambda: settings)
        client = httpx.Client(transport=httpx.MockTransport(record))
        monkeypatch.setattr(llm_provider, "_http", lambda: client)
        return seen

    return install


def test_chain_skips_providers_without_keys():
    assert _settings().llm_chain == ["gemini", "groq"]
    assert _settings(groq_api_key=None).llm_chain == ["gemini"]
    assert _settings(llm_provider="groq, gemini").llm_chain == ["groq", "gemini"]
    assert _settings(gemini_api_key=None, groq_api_key=None).llm_enabled is False
    assert _settings(llm_provider="none").llm_enabled is False


def test_gemini_success_and_request_shape(wire):
    seen = wire(_settings(), lambda r: _gemini_ok(INTENT))
    intent = llm_provider.extract_intent("something spicy under 150")
    assert intent is not None and intent.max_price == 150 and "spicy" in intent.flavours
    assert len(seen) == 1
    req = seen[0]
    assert req.url.host == "generativelanguage.googleapis.com"
    assert req.headers["x-goog-api-key"] == "test-gemini"
    assert "key" not in req.url.params, "the key must travel in a header, never the URL"
    body = json.loads(req.content)
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert body["contents"][0]["parts"][0]["text"] == "something spicy under 150"


def test_falls_back_to_groq_when_gemini_rate_limited(wire):
    def handler(r: httpx.Request) -> httpx.Response:
        if r.url.host == "generativelanguage.googleapis.com":
            return httpx.Response(429, json={"error": {"status": "RESOURCE_EXHAUSTED"}})
        return _groq_ok(INTENT)

    seen = wire(_settings(), handler)
    intent = llm_provider.extract_intent("spicy")
    assert intent is not None and intent.cuisines == ["south_indian"]
    assert [r.url.host for r in seen] == ["generativelanguage.googleapis.com", "api.groq.com"]
    groq = seen[1]
    assert groq.headers["authorization"] == "Bearer test-groq"
    assert json.loads(groq.content)["response_format"] == {"type": "json_object"}


def test_invalid_json_from_gemini_falls_back(wire):
    def handler(r: httpx.Request) -> httpx.Response:
        if r.url.host == "generativelanguage.googleapis.com":
            return _gemini_ok({"max_price": "cheap please"})  # fails schema validation
        return _groq_ok(INTENT)

    assert wire(_settings(), handler) is not None
    assert llm_provider.extract_intent("x").max_price == 150


def test_all_providers_failing_returns_none(wire):
    def handler(r: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out")

    wire(_settings(), handler)
    assert llm_provider.extract_intent("spicy") is None
    assert llm_provider.explain("spicy", [], {}) is None


def test_explain_uses_chain(wire):
    wire(_settings(), lambda r: _gemini_ok({"text": "  These fit your budget.  "}))
    assert llm_provider.explain("spicy", [{"name": "Demo dish"}], {}) == "These fit your budget."


def test_status_reports_chain_and_privacy_notice(monkeypatch):
    monkeypatch.setattr(llm_provider, "get_settings", lambda: _settings())
    st = llm_provider.status()
    assert st["enabled"] and st["provider"] == "Google Gemini → Groq"
    assert "Google" in st["notice"] and "personal details" in st["notice"]

    monkeypatch.setattr(llm_provider, "get_settings", lambda: _settings(llm_provider="none"))
    assert llm_provider.status() == {"enabled": False, "provider": "rule_based", "notice": None}
