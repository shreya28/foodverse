"""Daily AI budget: per-visitor and site-wide caps fall back to the rule-based engine."""

import pytest
from sqlalchemy import delete, select

from app.core import database
from app.core.config import get_settings
from app.integrations import llm_provider
from app.models import AiUsage
from app.services import ai_quota
from app.services.intent import parse_rule_based


@pytest.fixture
def fake_llm(monkeypatch):
    """LLM 'configured' with small limits; provider calls are stubbed and counted."""
    calls = {"intent": 0, "explain": 0}

    def setup(visitor: int, site: int):
        s = get_settings().model_copy(
            update={"llm_provider": "gemini", "gemini_api_key": "test", "ai_visitor_daily_limit": visitor, "ai_daily_limit": site}
        )
        monkeypatch.setattr(ai_quota, "get_settings", lambda: s)

        def intent(text):
            calls["intent"] += 1
            return parse_rule_based(text)

        def explain(*_a, **_k):
            calls["explain"] += 1
            return "AI wording."

        monkeypatch.setattr(llm_provider, "extract_intent", intent)
        monkeypatch.setattr(llm_provider, "explain", explain)
        with database.SessionLocal() as db:
            db.execute(delete(AiUsage))
            db.commit()
        return calls

    return setup


def _ask(client, text="something spicy under 150"):
    cid = client.post("/api/crave/conversations", json={}).json()["conversation"]["id"]
    r = client.post(f"/api/crave/conversations/{cid}/messages", json={"content": text})
    assert r.status_code == 201, r.text
    return r.json()["assistant_message"]


def test_visitor_limit_falls_back_to_rules(client, fake_llm):
    calls = fake_llm(visitor=2, site=100)
    first, second, third = _ask(client), _ask(client), _ask(client)
    assert [m["meta"]["engine"] for m in (first, second, third)] == ["llm", "llm", "rule_based"]
    assert first["meta"]["ai_notice"] is None
    assert "today's AI-assisted answers" in third["meta"]["ai_notice"]
    assert third["recommendations"], "the rule-based answer still recommends dishes"
    assert calls == {"intent": 2, "explain": 2}, "no provider calls after the limit"


def test_site_limit_applies_across_visitors(client, anon, fake_llm):
    from tests.conftest import register

    fake_llm(visitor=10, site=1)
    assert _ask(client)["meta"]["engine"] == "llm"
    register(anon)
    other = _ask(anon)
    assert other["meta"]["engine"] == "rule_based"
    assert "FoodVerse has used today's AI allowance" in other["meta"]["ai_notice"]


def test_visitor_ip_is_stored_only_as_hash(client, fake_llm):
    fake_llm(visitor=5, site=5)
    _ask(client)
    with database.SessionLocal() as db:
        keys = db.scalars(select(AiUsage.key)).all()
    assert "all" in keys
    visitor = [k for k in keys if k != "all"]
    assert len(visitor) == 1 and visitor[0].startswith("v:") and "testclient" not in visitor[0]


def test_no_llm_means_no_counting(client, monkeypatch):
    s = get_settings().model_copy(update={"llm_provider": "none"})
    monkeypatch.setattr(ai_quota, "get_settings", lambda: s)
    with database.SessionLocal() as db:
        db.execute(delete(AiUsage))
        db.commit()
    m = _ask(client)
    assert m["meta"]["engine"] == "rule_based" and m["meta"]["ai_notice"] is None
    with database.SessionLocal() as db:
        assert db.scalars(select(AiUsage)).all() == []
