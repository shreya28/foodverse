"""ML: metrics, reproducible synthetic data, training with baselines, approval-gated promotion,
safe inference (hard constraints first), feedback capture and forecasts."""

import uuid

import numpy as np
import pytest
from sqlalchemy import select, update

from app.core import database
from app.ml import registry
from app.ml.evaluation.metrics import mae, mrr, ndcg_at_k, precision_at_k, recall_at_k, rmse
from app.ml.synthetic import items_from_catalogue, simulate
from app.models import ApprovalRequest
from app.models.ml import ModelVersion


def _db():
    return database.SessionLocal()


def test_ranking_metrics():
    ranked, relevant = ["a", "b", "c", "d"], {"b", "d"}
    assert precision_at_k(ranked, relevant, 2) == 0.5
    assert recall_at_k(ranked, relevant, 2) == 0.5
    assert mrr(ranked, relevant) == 0.5
    assert ndcg_at_k(["b", "d", "a"], relevant, 2) == pytest.approx(1.0)
    assert 0 < ndcg_at_k(ranked, relevant, 4) < 1
    assert mae(np.array([1, 2]), np.array([2, 2])) == 0.5 and rmse(np.array([0, 0]), np.array([3, 4])) == pytest.approx(3.5355, 1e-3)


def test_synthetic_data_is_reproducible():
    from app.services.catalogue import load_items

    db = _db()
    try:
        items = items_from_catalogue(load_items(db))
    finally:
        db.close()
    a = simulate(items, n_users=20, days=10)
    b = simulate(items, n_users=20, days=10)
    assert [(e.user_id, e.item_id) for e in a.events] == [(e.user_id, e.item_id) for e in b.events]
    veg_users = {u.id for u in a.users if u.veg_only}
    diet = {i.id: i.diet for i in items}
    assert all(diet[e.item_id] == "veg" for e in a.events if e.user_id in veg_users)


def test_artifacts_never_use_pickle():
    blob = registry.pack({"ids": np.array(["x", "y"]), "m": np.eye(2, dtype=np.float32)})
    out = registry.unpack(blob)
    assert out["ids"].tolist() == ["x", "y"]
    with pytest.raises(ValueError):
        registry.unpack(registry.pack({"obj": np.array([{"a": 1}], dtype=object)}))


@pytest.fixture(scope="module")
def trained_recommender():
    from app.ml.training.recommender import train

    db = _db()
    try:
        out = train(db, n_users=80, days=60)
        db.commit()
        yield out
    finally:
        db.execute(update(ModelVersion).where(ModelVersion.name == "recommender").values(status="archived"))
        db.commit()
        db.close()


def test_training_reports_baselines_and_stays_a_candidate(trained_recommender):
    db = _db()
    try:
        mv = db.get(ModelVersion, uuid.UUID(trained_recommender["model_id"]))
        assert mv.status == "candidate" and mv.data_summary["synthetic"] is True
        assert {"popularity", "rules_preference_score", "content_only", "collaborative_only"} <= set(mv.metrics["baselines"])
        assert 0 <= mv.metrics["model"]["ndcg@10"] <= 1 and mv.metrics["model"]["users_evaluated"] > 0
        assert "declared_food_dna_content" in mv.metrics["cold_start"]
        req = db.scalar(select(ApprovalRequest).where(ApprovalRequest.kind == "model_promotion",
                                                      ApprovalRequest.payload["model_id"].astext == str(mv.id)))
        assert req is not None and req.status == "pending" and req.payload["synthetic_evaluation"] is True
        assert registry.production(db, "recommender") is None or registry.production(db, "recommender").id != mv.id
    finally:
        db.close()


def test_promotion_needs_admin_then_recommendations_use_the_model(trained_recommender, admin_client, student_with_dna):
    db = _db()
    try:
        req = db.scalar(select(ApprovalRequest).where(ApprovalRequest.payload["model_id"].astext == trained_recommender["model_id"]))
    finally:
        db.close()
    before = student_with_dna.get("/api/v1/ml/recommendations").json()
    assert before["model"]["version"] == "rules-v1"  # nothing promoted yet
    assert student_with_dna.post(f"/api/v1/admin/approvals/{req.id}/decision", json={"approve": True}).status_code == 404
    assert admin_client.post(f"/api/v1/admin/approvals/{req.id}/decision", json={"approve": True}).json()["status"] == "approved"

    r = student_with_dna.get("/api/v1/ml/recommendations?k=10").json()
    assert r["model"]["version"].startswith("recommender-") and r["model"]["cold_start"] is True
    assert r["items"], r
    # Hard constraints still apply: the fixture student is vegetarian with a peanut allergy.
    for it in r["items"]:
        assert it["diet"] == "veg"
        assert "peanut" not in [a.lower() for a in (it.get("nutrition") or {}).get("allergens", [])]
        assert it["match"]["breakdown"]["model_version"].startswith("recommender-")
        assert set(it["ml_factors"]) == {"content_match", "similar_students", "popularity"}

    rid = r["items"][0]["recommendation_id"]
    assert student_with_dna.post("/api/v1/ml/recommendations/feedback", json={"recommendation_id": rid, "action": "dismissed"}).status_code == 200
    assert student_with_dna.post("/api/v1/ml/recommendations/feedback", json={"recommendation_id": rid, "action": "up"}).status_code == 200
    assert student_with_dna.post("/api/v1/ml/recommendations/feedback",
                                 json={"recommendation_id": str(uuid.uuid4()), "action": "up"}).status_code == 404


def test_model_registry_is_admin_only(client, admin_client, trained_recommender):
    assert client.get("/api/v1/ml/models").status_code == 404
    items = admin_client.get("/api/v1/ml/models?name=recommender").json()["items"]
    assert any(i["id"] == trained_recommender["model_id"] for i in items)
    m = admin_client.get(f"/api/v1/ml/models/{trained_recommender['model_id']}/metrics").json()
    assert m["data_summary"]["split"].startswith("global temporal") and "grid" in m["metrics"]["validation"]


def test_budget_forecast_is_explained(client):
    client.put("/api/pocket/budget", json={"monthly_limit": 4000, "alert_threshold_pct": 80})
    for amt in (120, 90, 150):
        client.post("/api/pocket/expenses", json={"amount": amt, "category": "meals"})
    f = client.get("/api/v1/ml/budget/forecast").json()
    assert f["spent_so_far"] == 360 and f["projected_month_total"] >= f["spent_so_far"]
    assert f["budget"] == 4000 and 0 <= f["probability_over_budget"] <= 1
    assert len(f["explanation"]) >= 3 and "₹" in f["explanation"][0]
    assert f["model"]["status"].startswith("default") or f["model"]["fitted_on"].startswith("simulated")


def test_budget_model_trains_and_detects_spikes():
    from app.ml.budget_prediction.forecast import train, unusual_days

    db = _db()
    try:
        out = train(db, n_users=30)
        db.rollback()
    finally:
        db.close()
    m = out["metrics"]
    # w = 0 reproduces the month-to-date baseline, so the validation-chosen w can never be worse on validation.
    grid = {g["w"]: g["val_mae"] for g in m["backtest"]["grid"]}
    assert min(grid.values()) <= grid[0.0]
    assert m["model"]["mae"] > 0 and m["baselines"]["month_to_date_average"]["mae"] > 0
    assert m["unusual_spend_detection"]["recall"] > 0.5
    from datetime import date, timedelta

    series = np.array([100, 0, 120, 90, 110, 0, 950, 100, 95], dtype=np.float32)
    flagged = unusual_days(series, [date(2026, 12, 1) + timedelta(days=i) for i in range(len(series))])
    assert [d["date"] for d in flagged] == ["2026-12-07"]


def test_demand_forecast_requires_an_approved_model(client):
    r = client.get("/api/v1/ml/food-demand/forecast").json()
    assert r["available"] is False
    assert client.get("/api/v1/ml/food-demand/forecast?cuisine=klingon").status_code == 422


def test_demand_model_trains_on_synthetic_history():
    from app.ml.forecasting import demand

    db = _db()
    try:
        demand.store_synthetic_history(db, n_users=60, days=45)
        out = demand.train(db, refresh_synthetic=False)
        mv = db.get(ModelVersion, uuid.UUID(out["model_id"]))
        assert mv.data_summary["synthetic"] is True
        assert {"seasonal_naive_7d", "historical_mean_cuisine_weekday_hour"} <= set(out["metrics"]["baselines"])
        mv.status = "production"
        db.flush()
        fc = demand.forecast(db, "south_indian", 12)
        assert fc["available"] and fc["synthetic"] and "simulated" in fc["label"]
        assert all(p["low"] <= p["orders"] <= p["high"] for p in fc["series"][0]["points"])
    finally:
        db.rollback()
        db.close()


def test_training_without_scikit_learn_explains_where_to_run_it(admin_client, monkeypatch):
    # The deployed API omits scikit-learn (function size limit); training then runs from a worker.
    import app.ml.training.pipelines as tp

    monkeypatch.setattr(tp, "SKLEARN_AVAILABLE", False)
    r = admin_client.post("/api/v1/ml/models/recommender/train")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "training_unavailable"
    assert "app.worker" in r.json()["error"]["message"]


def test_ml_payloads_are_plain_json(client):
    # The standard json module rejects NumPy scalars, whatever FastAPI version is installed.
    import json
    from datetime import date, timedelta

    import numpy as np

    from app.ml.budget_prediction.forecast import unusual_days
    from app.ml.jsonsafe import plain

    assert plain({"a": np.float32(1.5), "b": [np.int64(2)], "c": np.arange(2)}) == {"a": 1.5, "b": [2], "c": [0, 1]}
    # An unusual spending day is the case that leaked a float32 in production.
    series = np.array([100, 110, 90, 105, 95, 100, 900] + [0] * 21, dtype=np.float32)
    days = [date(2026, 12, 1) + timedelta(days=i) for i in range(28)]
    flagged = unusual_days(series, days)
    assert flagged
    json.dumps(flagged)
    for path in ("/api/v1/ml/budget/forecast", "/api/v1/ml/recommendations?k=3"):
        assert client.get(path).status_code == 200
