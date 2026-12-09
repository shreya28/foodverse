"""Platform foundation: admin access control, events, pipelines, health probes, LLM call records."""

import uuid

import pytest
from sqlalchemy import select, update

from app.core import database
from app.core.errors import AppError
from app.events import EventType, emit, process_pending
from app.events.bus import MAX_ATTEMPTS
from app.models import Event, PipelineRun, User
from app.tasks import runner
from app.tasks.registry import PIPELINES, Pipeline


def _events(user_id: str, type_: str) -> list[Event]:
    db = database.SessionLocal()
    try:
        return list(db.scalars(select(Event).where(Event.user_id == uuid.UUID(user_id), Event.type == type_)))
    finally:
        db.close()


def _first_item(client) -> dict:
    return client.get("/api/discover/items").json()["items"][0]


# ------------------------------------------------------------------ access control


def test_students_cannot_reach_admin_routes(client):
    for path in ("/api/v1/admin/pipeline-status", "/api/v1/admin/audit", "/api/v1/admin/events/summary"):
        assert client.get(path).status_code == 404  # not advertised to students
    assert client.post("/api/v1/admin/pipelines/events.process/run").status_code == 404


def test_anonymous_cannot_reach_admin_routes(anon):
    assert anon.get("/api/v1/admin/pipeline-status").status_code == 401


def test_admin_sees_pipelines_and_actions_are_audited(admin_client):
    r = admin_client.get("/api/v1/admin/pipeline-status")
    assert r.status_code == 200
    names = {p["pipeline"] for p in r.json()["pipelines"]}
    assert {"events.process", "maintenance.retention"} <= names
    r = admin_client.post("/api/v1/admin/pipelines/events.process/run")
    assert r.status_code == 200 and r.json()["status"] == "succeeded"
    audit = admin_client.get("/api/v1/admin/audit").json()["items"]
    assert audit[0]["action"] == "pipeline.run" and audit[0]["target"] == "events.process"
    assert admin_client.get("/api/auth/me").json()["user"]["role"] == "admin"


def test_demo_account_is_never_admin(anon, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "demo_login_enabled", True)
    db = database.SessionLocal()
    db.execute(update(User).where(User.is_demo.is_(True)).values(role="admin"))
    db.commit()
    try:
        assert anon.post("/api/auth/demo").status_code == 200
        assert anon.get("/api/v1/admin/pipeline-status").status_code == 404
        assert anon.get("/api/auth/me").json()["user"]["role"] == "student"
    finally:
        db.execute(update(User).where(User.is_demo.is_(True)).values(role="student"))
        db.commit()
        db.close()


# ------------------------------------------------------------------ events


def test_changes_emit_events_in_the_same_transaction(client):
    item = _first_item(client)
    assert client.post(f"/api/items/{item['id']}/save").status_code == 201
    assert len(_events(client.user["id"], "FOOD_SAVED")) == 1
    r = client.post("/api/pocket/expenses", json={"amount": 80, "category": "meals", "note": "lunch"})
    assert r.status_code == 201, r.text
    ev = _events(client.user["id"], "EXPENSE_RECORDED")
    assert len(ev) == 1 and ev[0].payload["amount"] == 80.0 and ev[0].status == "pending"
    assert client.delete(f"/api/items/{item['id']}/save").status_code == 200
    assert len(_events(client.user["id"], "FOOD_UNSAVED")) == 1


def test_client_events_are_validated_and_deduplicated(client):
    item = _first_item(client)
    body = {"type": "FOOD_VIEWED", "food_item_id": item["id"], "source": "discover"}
    assert client.post("/api/v1/events", json=body).json() == {"accepted": True}
    assert client.post("/api/v1/events", json=body).json() == {"accepted": False}  # same 10-minute bucket
    assert client.post("/api/v1/events", json={"type": "EXPENSE_RECORDED"}).status_code == 422  # server-only type
    missing = {"type": "FOOD_VIEWED", "food_item_id": str(uuid.uuid4())}
    assert client.post("/api/v1/events", json=missing).status_code == 404


def test_cannot_report_events_about_another_students_recommendation(client):
    from app.models import Recommendation

    db = database.SessionLocal()
    other = db.scalar(select(Recommendation).where(Recommendation.user_id != uuid.UUID(client.user["id"])).limit(1))
    db.close()
    assert other is not None  # the seeded demo student has recommendations
    r = client.post("/api/v1/events", json={"type": "RECOMMENDATION_DISMISSED", "recommendation_id": str(other.id)})
    assert r.status_code == 404


def test_invalid_payload_is_refused():
    db = database.SessionLocal()
    try:
        with pytest.raises(AppError):
            emit(db, EventType.FOOD_VIEWED, {"food_item_id": "not-a-uuid"})
    finally:
        db.rollback()
        db.close()


def test_failing_handler_retries_then_quarantines(monkeypatch):
    from app.events import bus

    calls = {"n": 0}

    def boom(db, ev):
        calls["n"] += 1
        raise RuntimeError("handler bug")

    monkeypatch.setitem(bus._handlers, EventType.SURPLUS_LISTING_EXPIRING, [boom])
    db = database.SessionLocal()
    lid = uuid.uuid4()
    emit(db, EventType.SURPLUS_LISTING_EXPIRING, {"listing_id": lid, "quantity": 1, "price": 10}, entity_id=lid)
    db.commit()
    for _ in range(MAX_ATTEMPTS + 1):
        process_pending(db)
    ev = db.scalar(select(Event).where(Event.entity_id == str(lid)))
    assert ev.status == "quarantined" and ev.attempts == MAX_ATTEMPTS and "handler bug" in ev.last_error
    assert calls["n"] == MAX_ATTEMPTS  # quarantined events are not retried again
    db.close()


# ------------------------------------------------------------------ pipelines


def test_pipeline_failure_is_recorded_and_retried(monkeypatch):
    state = {"fail": True}

    def flaky(db):
        if state["fail"]:
            raise ValueError("source unavailable")
        return {"rows": 3}

    monkeypatch.setitem(PIPELINES, "test.flaky", Pipeline("test.flaky", "test", flaky, None, 3))
    first = runner.run_pipeline("test.flaky", "test")
    assert first["status"] == "failed" and "source unavailable" in first["error"]
    state["fail"] = False
    second = runner.retry_run(uuid.UUID(first["run_id"]))
    assert second["status"] == "succeeded" and second["attempt"] == 2 and second["stats"] == {"rows": 3}
    db = database.SessionLocal()
    assert db.get(PipelineRun, uuid.UUID(second["run_id"])).retry_of == uuid.UUID(first["run_id"])
    db.close()


def test_pipeline_does_not_run_twice_at_once(monkeypatch):
    seen = {}

    def nested(db):
        seen["inner"] = runner.run_pipeline("test.nested", "test")
        return {}

    monkeypatch.setitem(PIPELINES, "test.nested", Pipeline("test.nested", "test", nested, None, 1))
    outer = runner.run_pipeline("test.nested", "test")
    assert outer["status"] == "succeeded" and seen["inner"]["status"] == "skipped"


def test_cron_requires_secret(anon, monkeypatch):
    from app.core.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "cron_secret", None)
    assert anon.get("/api/v1/internal/cron").status_code == 404
    monkeypatch.setattr(s, "cron_secret", "x" * 32)
    assert anon.get("/api/v1/internal/cron", headers={"Authorization": "Bearer wrong"}).status_code == 401


# ------------------------------------------------------------------ health


def test_health_probes(anon):
    assert anon.get("/health/live").json() == {"status": "live"}
    r = anon.get("/health/ready")
    assert r.json()["checks"]["database"] == "ok" and r.json()["checks"]["pgvector"] == "ok"
    assert anon.get("/api/v1/health/live").status_code == 200
    assert anon.get("/api/health").status_code == 200  # the original endpoint still works


# ------------------------------------------------------------------ LLM call records


def test_llm_calls_are_recorded_without_content(monkeypatch):
    import httpx

    from app.integrations import llm_provider
    from app.models import LlmCall

    s = llm_provider.get_settings().model_copy(update={"llm_provider": "gemini", "gemini_api_key": "test-key"})
    monkeypatch.setattr(llm_provider, "get_settings", lambda: s)
    body = {"candidates": [{"content": {"parts": [{"text": '{"text": "Fits your budget."}'}]}}],
            "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 9}}
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))
    monkeypatch.setattr(llm_provider, "_http", lambda: client)
    assert llm_provider.explain("something spicy", [{"name": "Dosa"}], {}) == "Fits your budget."
    db = database.SessionLocal()
    row = db.scalar(select(LlmCall).order_by(LlmCall.created_at.desc()).limit(1))
    db.close()
    assert row.provider == "gemini" and row.prompt == "crave_explain" and row.prompt_version == 3
    assert (row.input_tokens, row.output_tokens, row.ok) == (120, 9, True)
    assert {c.name for c in LlmCall.__table__.columns}.isdisjoint({"content", "prompt_text", "reply"})
