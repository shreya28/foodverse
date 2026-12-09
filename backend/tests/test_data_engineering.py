"""Data engineering: ingestion contracts, quarantine, schema-change detection, event-driven features,
budget alerts, aggregates, quality checks and monitors."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text

from app.core import database
from app.data_engineering import aggregates, ingestion, monitoring, quality
from app.events import process_pending
from app.models import (
    ApprovalRequest,
    Notification,
    QuarantinedRecord,
    SchemaObservation,
    UserItemInteraction,
)


def _db():
    return database.SessionLocal()


def _good_record(name: str = "Test Kothu Parotta", **over) -> dict:
    rec = ingestion.demo_catalogue_records()[0] | {"name": name, "price": 110}
    rec.update(over)
    return rec


# ------------------------------------------------------------------ ingestion


def test_ingestion_cleans_validates_quarantines_and_detects_changes():
    db = _db()
    try:
        records = [
            _good_record("Test Kothu Parotta", cuisine="South Indian", price="₹ 115", flavour_tags="Spicy, Crispy"),
            _good_record("Test Kothu Parotta", price=120),  # duplicate key within the batch: last one wins
            _good_record("Test Bad Price", price=-5),
            {k: v for k, v in _good_record("Test No Diet").items() if k != "diet"},  # missing required field
            _good_record("Test Unknown Rest", restaurant_slug="no-such-restaurant"),
            "not a record",
        ]
        stats = ingestion.ingest(db, "catalogue.food_items", records)
        db.commit()
        assert stats["received"] == 6 and stats["duplicates_in_batch"] == 1
        assert stats["inserted"] == 1 and stats["quarantined"] == 4
        reasons = {r.natural_key.split("/")[-1]: r.reason for r in db.scalars(
            select(QuarantinedRecord).where(QuarantinedRecord.natural_key.like("%test-%")))}
        assert reasons["test-bad-price"] == "validation"
        assert reasons["test-no-diet"] == "schema_breaking"
        assert reasons["test-unknown-rest"] == "apply_error"
        obs = db.scalar(select(SchemaObservation).where(SchemaObservation.field == "diet"))
        assert obs.breaking and obs.change == "missing_required" and obs.status == "pending"

        from app.models import FoodItem

        item = db.scalar(select(FoodItem).where(FoodItem.name == "Test Kothu Parotta"))
        assert float(item.price) == 120 and item.cuisine == "south_indian"
        again = ingestion.ingest(db, "catalogue.food_items", [_good_record("Test Kothu Parotta", price=120)])
        assert again["unchanged"] == 1 and again["inserted"] == again["updated"] == 0
        changed = ingestion.ingest(db, "catalogue.food_items", [_good_record("Test Kothu Parotta", price=125)])
        assert changed["updated"] == 1
        db.commit()
    finally:
        db.close()


def test_new_fields_are_flagged_not_loaded():
    db = _db()
    try:
        stats = ingestion.ingest(db, "catalogue.food_items", [_good_record("Test Extra Field", loyalty_points=40)])
        db.commit()
        assert stats["inserted"] == 1 and stats["schema_flags"] == 1
        obs = db.scalar(select(SchemaObservation).where(SchemaObservation.field == "loyalty_points"))
        assert obs.change == "added" and not obs.breaking
    finally:
        db.close()


def test_verified_nutrition_must_cite_a_source():
    db = _db()
    try:
        rec = _good_record("Test Verified")
        rec["nutrition"] = rec["nutrition"] | {"source_type": "verified", "source_note": ""}
        stats = ingestion.ingest(db, "catalogue.food_items", [rec])
        db.commit()
        assert stats["quarantined"] == 1
    finally:
        db.close()


def test_admin_ingest_endpoint_and_schema_review(admin_client, client):
    rec = _good_record("Test Admin Upload", spice_note="hot")
    assert client.post("/api/v1/admin/ingest/catalogue.food_items", json={"records": [rec]}).status_code == 404
    r = admin_client.post("/api/v1/admin/ingest/catalogue.food_items", json={"records": [rec]})
    assert r.status_code == 200 and r.json()["inserted"] == 1
    pending = admin_client.get("/api/v1/admin/schema-changes").json()["items"]
    added = next(p for p in pending if p["field"] == "spice_note")
    breaking = next((p for p in pending if p["breaking"]), None)
    assert admin_client.post(f"/api/v1/admin/schema-changes/{added['id']}/decision", json={"decision": "accept"}).json()["status"] == "accepted"
    if breaking:
        r = admin_client.post(f"/api/v1/admin/schema-changes/{breaking['id']}/decision", json={"decision": "accept"})
        assert r.status_code == 409  # breaking changes cannot be waved through
    sources = admin_client.get("/api/v1/admin/sources").json()["sources"]
    assert any(s["name"] == "catalogue.food_items" and "fictional" in s["origin"] for s in sources)


# ------------------------------------------------------------------ event-driven processing


def test_events_update_interactions_and_budget_alerts(client):
    uid = uuid.UUID(client.user["id"])
    item = client.get("/api/discover/items").json()["items"][0]
    client.post("/api/v1/events", json={"type": "FOOD_VIEWED", "food_item_id": item["id"]})
    client.post(f"/api/items/{item['id']}/save")
    r = client.put("/api/pocket/budget", json={"monthly_limit": 1000, "daily_target": 100, "alert_threshold_pct": 80})
    assert r.status_code == 200, r.text
    assert client.post("/api/pocket/expenses", json={"amount": 90, "category": "meals"}).status_code == 201

    db = _db()
    try:
        import app.data_engineering.handlers  # noqa: F401

        process_pending(db)
        ui = db.get(UserItemInteraction, (uid, uuid.UUID(item["id"])))
        assert ui.views == 1 and ui.saves == 1
        notes = db.scalars(select(Notification).where(Notification.user_id == uid)).all()
        assert any("90%" in n.title or "80%" in n.title for n in notes), [n.title for n in notes]
        process_pending(db)  # processing twice must not duplicate alerts
        assert len(db.scalars(select(Notification).where(Notification.user_id == uid)).all()) == len(notes)
    finally:
        db.close()
    mine = client.get("/api/v1/notifications").json()
    assert mine["unread"] >= 1
    assert client.post(f"/api/v1/notifications/{mine['items'][0]['id']}/read").json() == {"read": True}


def test_students_only_see_their_own_notifications(client):
    from app.main import app
    from fastapi.testclient import TestClient

    from tests.conftest import register

    db = _db()
    n = Notification(user_id=uuid.UUID(client.user["id"]), audience="student", kind="test", title="Private", body="")
    db.add(n)
    db.commit()
    nid = n.id
    db.close()
    with TestClient(app) as other:
        register(other, "Other Student")
        assert other.get("/api/v1/notifications").json()["items"] == []
        assert other.post(f"/api/v1/notifications/{nid}/read").status_code == 404


# ------------------------------------------------------------------ aggregates and features


def test_aggregates_and_feature_rebuild_are_idempotent(client):
    item = client.get("/api/discover/items").json()["items"][1]
    client.post("/api/v1/events", json={"type": "FOOD_VIEWED", "food_item_id": item["id"]})
    db = _db()
    try:
        first = (aggregates.refresh_demand(db), aggregates.rebuild_interactions(db))
        second = (aggregates.refresh_demand(db), aggregates.rebuild_interactions(db))
        assert first == second and first[0] >= 1
        aggregates.refresh_spend(db)
        users = aggregates.rebuild_user_features(db)
        items = aggregates.rebuild_item_features(db)
        db.commit()
        assert users >= 1 and items >= 60
        row = db.execute(text("SELECT cuisine_affinity FROM features.user_features WHERE user_id = :u"),
                         {"u": uuid.UUID(client.user["id"])}).scalar()
        assert row and abs(sum(row.values()) - 1) < 0.01
    finally:
        db.close()


# ------------------------------------------------------------------ monitors


def test_quality_checks_report_and_flag_problems(admin_client):
    db = _db()
    try:
        db.execute(text("""UPDATE nutrition_information SET calories = 5 WHERE food_item_id =
                           (SELECT id FROM food_items ORDER BY name LIMIT 1)"""))
        db.commit()
        summary = quality.run_checks(db)
        db.commit()
        assert summary["pass"] + summary["warn"] + summary["fail"] == len(quality.CHECKS)
    finally:
        db.rollback()
        db.close()
    report = admin_client.get("/api/v1/admin/data-quality").json()
    macro = next(c for c in report["checks"] if c["check"] == "macro_energy_mismatch_rate")
    assert macro["metric"] > 0 and macro["remediation"]


def test_pipeline_monitor_escalates_exhausted_failures(monkeypatch):
    from app.tasks import runner
    from app.tasks.registry import PIPELINES, Pipeline

    def broken(db):
        raise RuntimeError("upstream down")

    monkeypatch.setitem(PIPELINES, "test.broken", Pipeline("test.broken", "test", broken, None, 1))
    runner.run_pipeline("test.broken", "test")
    db = _db()
    try:
        out = monitoring.monitor_pipelines(db)
        assert any("test.broken" in a for a in out["actions"])
        n = db.scalar(select(Notification).where(Notification.audience == "admin", Notification.title.like("%test.broken%")))
        assert n is not None and "upstream down" in n.body
    finally:
        db.close()


def test_feature_drift_psi():
    assert monitoring.psi([10, 10, 10, 10], [10, 10, 10, 10]) < 0.01
    assert monitoring.psi([10, 10, 10, 10], [40, 0, 0, 0]) > 0.2


def test_last_call_expiry_emits_once():
    from app.models import Event, SurplusListing

    db = _db()
    try:
        lst = db.scalar(select(SurplusListing).where(SurplusListing.status == "active").limit(1))
        lst.collect_from = datetime.now(UTC) - timedelta(hours=1)
        lst.collect_until = datetime.now(UTC) + timedelta(minutes=10)
        lst.best_before = lst.collect_until
        db.commit()
        first = monitoring.last_call_expiry(db)
        second = monitoring.last_call_expiry(db)
        db.commit()
        assert first["expiring_events"] >= 1 and second["expiring_events"] == 0
        assert db.scalar(select(Event).where(Event.type == "SURPLUS_LISTING_EXPIRING", Event.entity_id == str(lst.id)))
    finally:
        db.close()


def test_approval_requires_admin_decision(admin_client):
    from app.core.approvals import EXECUTORS, request_approval

    ran = {}
    EXECUTORS["data_deletion"] = lambda db, payload: ran.setdefault("payload", payload) or {"deleted": 0}
    db = _db()
    try:
        assert request_approval(db, "data_deletion", "Delete test rows", {"table": "x"}, "test")
        assert not request_approval(db, "data_deletion", "Delete test rows", {"table": "x"}, "test")  # no duplicates
        db.commit()
        req = db.scalar(select(ApprovalRequest).where(ApprovalRequest.title == "Delete test rows"))
    finally:
        db.close()
    assert ran == {}  # nothing happens before a decision
    r = admin_client.post(f"/api/v1/admin/approvals/{req.id}/decision", json={"approve": True})
    assert r.status_code == 200 and r.json()["status"] == "approved" and ran["payload"] == {"table": "x"}
    assert admin_client.post(f"/api/v1/admin/approvals/{req.id}/decision", json={"approve": True}).status_code == 409
    del EXECUTORS["data_deletion"]
