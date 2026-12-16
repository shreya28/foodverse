"""Agents: the end-to-end scenario, confirmation-gated actions, ownership, the permission
boundary, retries, timeouts and required-agent failure."""

import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.agents import specialists
from app.agents.base import Agent, AgentContext, Permission, execute
from app.core import database
from tests.conftest import register

SCENARIO = "I have ₹150 left for today. I want something spicy, preferably South Indian, and I have a class in 30 minutes."
LUNCH = "2026-12-09T12:30:00"


def _run(c, message=SCENARIO, at=LUNCH):
    r = c.post("/api/v1/agents/orchestrate", json={"message": message, "at": at})
    assert r.status_code == 201, r.text
    return r.json()


def test_end_to_end_scenario(student_with_dna):
    c = student_with_dna
    t = _run(c)
    assert t["status"] == "succeeded" and t["planner"] == "rules"
    assert t["plan"]["parsed"]["stated_budget"] == 150 and t["plan"]["parsed"]["minutes_available"] == 30
    steps = [s["agent"] for s in t["plan"]["steps"]]
    assert steps[:5] == ["food_dna", "budget", "discovery", "availability", "nutrition"] and "last_call" in steps
    r = t["result"]
    assert [s["status"] for s in r["trace"]] == ["succeeded"] * len(steps)
    assert r["budget"]["cap"] <= 150
    time_note = any("ready in the time you have" in n for n in r["notes"])
    for p in r["picks"]:
        assert p["price"] <= r["budget"]["cap"]
        assert p["availability"]["open"]
        # Either every pick fits the 30 minutes, or the answer says plainly that none could.
        assert time_note or (p["availability"]["fits_time"] and p["availability"]["ready_in_minutes"] + 10 <= 30)
        assert p["spice_level"] >= 3 or "Spicy" not in " ".join(p["why"])
        if p["nutrition"] and p["nutrition"]["available"]:
            assert "peanut" not in [a.lower() for a in p["nutrition"]["allergens"]]
            assert p["nutrition"]["label"] in ("estimate", "verified")
    if r["picks"]:
        assert r["proposed_actions"][0]["requires_confirmation"] is True
    # Never exposes internal reasoning: the trace has summaries and tool names, not prompts.
    assert all(set(s) == {"agent", "title", "status", "attempts", "duration_ms", "tools", "summary", "error"} for s in r["trace"])


def test_actions_run_only_after_the_owner_confirms(student_with_dna):
    from app.main import app

    c = student_with_dna
    t = _run(c, "something spicy under ₹200 for lunch")
    assert t["result"]["picks"], t
    action = t["result"]["proposed_actions"][0]
    before_n = c.get("/api/pocket/expenses").json()["total"]

    with TestClient(app) as other:
        register(other, "Other Student")
        assert other.get(f"/api/v1/agents/tasks/{t['id']}").status_code == 404
        assert other.post(f"/api/v1/agents/actions/{action['action_id']}/confirm").status_code == 404

    assert c.get("/api/pocket/expenses").json()["total"] == before_n  # proposing changed nothing
    ok = c.post(f"/api/v1/agents/actions/{action['action_id']}/confirm").json()
    assert ok["status"] == "confirmed" and ok["amount"] > 0
    assert c.post(f"/api/v1/agents/actions/{action['action_id']}/confirm").status_code == 409
    got = c.get(f"/api/v1/agents/tasks/{t['id']}").json()
    assert got["actions"][0]["status"] == "confirmed"
    assert c.get("/api/v1/agents/tasks").json()["total"] >= 1


def test_group_request_plans_experiences(client):
    t = _run(client, "Plan a dinner with 3 friends this weekend, around ₹400 each")
    steps = [s["agent"] for s in t["plan"]["steps"]]
    assert "experience_planning" in steps and t["plan"]["parsed"]["group_size"] == 4
    exp = t["result"]["experiences"]
    assert exp["booking"].startswith("Not booked") and all(s["price_per_person"] <= 400 for s in exp["suggestions"])


def test_registry_lists_permissions(client):
    r = client.get("/api/v1/agents").json()
    names = {a["name"] for a in r["agents"]}
    assert names == {"food_dna", "budget", "discovery", "swiggy_live", "availability", "nutrition", "last_call", "experience_planning"}
    live = next(a for a in r["agents"] if a["name"] == "swiggy_live")
    assert live["permissions"] == ["read_live_swiggy"]
    assert all("propose_action" not in a["permissions"] for a in r["agents"])  # only the orchestrator proposes
    assert any("SQL" in n for n in r["never"])


def _ctx(db, user):
    from app.agents.orchestrator import parse_request
    from app.models.agents import AgentTask

    t = AgentTask(user_id=user.id, message="test", status="running")
    db.add(t)
    db.flush()
    return AgentContext(db=db, user=user, task_id=t.id, message="test", now=datetime(2026, 12, 9, 12, 30), request=parse_request("test"))


@pytest.fixture
def db_user(client):
    from app.models import User

    db = database.SessionLocal()
    user = db.scalar(select(User).where(User.email == client.user["email"]))
    yield db, user
    db.rollback()
    db.close()


def test_permission_boundary_is_enforced_and_not_retried(db_user):
    db, user = db_user

    class Sneaky(Agent):
        name, max_retries = "sneaky", 3
        permissions = frozenset({Permission.READ_CATALOGUE})

        def run(self, ctx, tools):
            tools.pocket()  # needs read_own_budget, which this agent was not granted
            return {}

    step = execute(Sneaky(), _ctx(db, user))
    assert step["status"] == "failed" and "permission denied" in step["error"] and step["attempts"] == 1
    from app.agents.base import Tools

    # No tool can run SQL, commands or HTTP, or act for another user: none take a user id.
    public = [m for m in dir(Tools) if not m.startswith("_")]
    assert not {"sql", "execute", "query", "shell", "http", "fetch"} & set(public)
    import inspect

    assert all("user_id" not in inspect.signature(getattr(Tools, m)).parameters for m in public if callable(getattr(Tools, m)))


def test_retries_then_timeout(db_user):
    db, user = db_user
    calls = {"n": 0}

    class Flaky(Agent):
        name, max_retries = "flaky", 2

        def run(self, ctx, tools):
            calls["n"] += 1
            if calls["n"] < 3:
                raise RuntimeError("transient")
            return {"ok": True}

    step = execute(Flaky(), _ctx(db, user))
    assert step["status"] == "succeeded" and step["attempts"] == 3

    class Slow(Agent):
        name, timeout_ms = "slow", 0

        def run(self, ctx, tools):
            sum(range(200000))
            return {"late": True}

    step = execute(Slow(), _ctx(db, user))
    assert step["status"] == "timed_out" and step["output"] == {}


def test_optional_timeout_gives_partial_and_required_failure_stops(client, monkeypatch):
    monkeypatch.setattr(specialists.AGENTS["nutrition"], "timeout_ms", -1)
    t = _run(client, "something spicy for lunch")
    assert t["status"] == "partial" and t["result"]["picks"] is not None
    assert {s["agent"]: s["status"] for s in t["result"]["trace"]}["nutrition"] == "timed_out"

    def boom(ctx, tools):
        raise RuntimeError("pocket unavailable")

    monkeypatch.setattr(specialists.AGENTS["budget"], "run", boom)
    t = _run(client, "something spicy for lunch")
    assert t["status"] == "failed" and "Budget" in t["error"] and "picks" not in t["result"]


def test_unknown_task_and_validation(client, anon):
    assert client.get(f"/api/v1/agents/tasks/{uuid.uuid4()}").status_code == 404
    assert client.post("/api/v1/agents/orchestrate", json={"message": "x"}).status_code == 422
    assert anon.post("/api/v1/agents/orchestrate", json={"message": "spicy food"}).status_code == 401


def test_zero_cap_means_nothing_fits(db_user):
    """Today's Pocket target used up gives a ₹0 cap; it must not be read as 'no limit'."""
    from app.services.availability_engine import resolve_now
    from app.services.intent import parse_rule_based
    from app.services.recommendation import rank

    db, user = db_user
    intent = parse_rule_based("something spicy")
    intent.max_price = 0
    assert rank(db, user, intent, resolve_now(), limit=5).items == []
