"""ML API: personalised recommendations and feedback, budget and demand forecasts, model registry."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.admin import audit, require_admin
from app.core.database import get_db
from app.core.errors import AppError, not_found
from app.ml.jsonsafe import plain
from app.core.security import RateLimiter, current_user
from app.data_engineering.contracts import CUISINES
from app.events import EventType, emit
from app.services.availability_engine import resolve_now

router = APIRouter(prefix="/api/v1/ml", tags=["ml"])
reco_limiter = RateLimiter(limit=60, window_seconds=60)


@router.get("/recommendations")
def recommendations(
    k: int = Query(8, ge=1, le=20),
    max_price: int | None = Query(None, ge=10, le=5000),
    cuisine: str | None = Query(None),
    open_now: bool = False,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    """Ranked dishes for the signed-in student. Hard constraints first; then rules blended with the
    approved ML model (if any). Every factor shown comes from the student's own data or the catalogue."""
    from app.ml.recommendation.service import scores_for
    from app.services.intent import CraveIntent
    from app.services.preference_engine import DnaView
    from app.services.recommendation import persist, rank

    reco_limiter.check(f"reco:{user.id}")
    if cuisine and cuisine not in CUISINES:
        raise AppError(422, "validation_error", "Unknown cuisine.")
    intent = CraveIntent(max_price=max_price, cuisines=[cuisine] if cuisine else [], availability="open_now" if open_now else "any")
    result = rank(db, user, intent, resolve_now(), limit=k)
    items = persist(db, user.id, result, source="home")
    from app.models import FoodPreference

    dna = DnaView.from_model(db.scalar(select(FoodPreference).where(FoodPreference.user_id == user.id)))
    ml = scores_for(db, user.id, dna.cuisines, [])
    for it in items:
        it["ml_factors"] = ml.factors.get(uuid.UUID(it["id"])) if ml else None
    db.commit()
    return plain({
        "items": items,
        "excluded": result.excluded,
        "price_cap": result.price_cap,
        "model": {"version": ml.model_version, "cold_start": ml.cold_start, "history_items": ml.history_items} if ml
        else {"version": "rules-v1", "cold_start": None, "note": "No ML model is approved yet; ranking uses the rule engine."},
    })


class FeedbackIn(BaseModel):
    recommendation_id: uuid.UUID
    action: Literal["clicked", "dismissed", "selected", "up", "down"]


@router.post("/recommendations/feedback")
def feedback(body: FeedbackIn, db: Session = Depends(get_db), user=Depends(current_user)):
    from app.models import Recommendation, RecommendationFeedback

    rec = db.get(Recommendation, body.recommendation_id)
    if rec is None or rec.user_id != user.id:
        raise not_found("Recommendation")
    if body.action in ("clicked", "dismissed"):
        t = EventType.RECOMMENDATION_CLICKED if body.action == "clicked" else EventType.RECOMMENDATION_DISMISSED
        emit(db, t, {"recommendation_id": rec.id, "food_item_id": rec.food_item_id, "rank": rec.rank, "score": rec.score,
                     "source": rec.source, "model_version": (rec.breakdown or {}).get("model_version", "rules-v1")},
             user_id=user.id, entity_type="recommendation", entity_id=rec.id, dedupe_key=f"{body.action}:{rec.id}")
    else:
        vote = "chosen" if body.action == "selected" else body.action
        fb = db.scalar(select(RecommendationFeedback).where(RecommendationFeedback.recommendation_id == rec.id))
        if fb is None:
            db.add(RecommendationFeedback(recommendation_id=rec.id, user_id=user.id, vote=vote))
        elif fb.vote != vote:
            fb.vote = vote
            emit(db, EventType.RECOMMENDATION_RATED, {"recommendation_id": rec.id, "food_item_id": rec.food_item_id, "vote": vote},
                 user_id=user.id, entity_type="recommendation", entity_id=rec.id)
    db.commit()
    return {"recorded": body.action}


@router.get("/budget/forecast")
def budget_forecast(db: Session = Depends(get_db), user=Depends(current_user)):
    from app.ml.budget_prediction.forecast import forecast_for_user

    return plain(forecast_for_user(db, user.id, resolve_now().date()))


@router.get("/food-demand/forecast")
def demand_forecast(cuisine: str | None = None, hours: int = Query(24, ge=1, le=168), db: Session = Depends(get_db), _=Depends(current_user)):
    from app.ml.forecasting.demand import forecast

    if cuisine and cuisine not in CUISINES:
        raise AppError(422, "validation_error", "Unknown cuisine.")
    return plain(forecast(db, cuisine, hours))


# ------------------------------------------------------------------ model registry (admin)


def _model_summary(m) -> dict:
    return {"id": str(m.id), "name": m.name, "version": m.version, "status": m.status, "trained_at": m.trained_at.isoformat(),
            "promoted_at": m.promoted_at.isoformat() if m.promoted_at else None, "primary": m.metrics.get("model"),
            "synthetic": bool(m.data_summary.get("synthetic")), "artifact_bytes": len(m.artifact)}


@router.get("/models")
def models(name: str | None = None, db: Session = Depends(get_db), _=Depends(require_admin)):
    from app.models.ml import ModelVersion

    q = select(ModelVersion).order_by(ModelVersion.trained_at.desc()).limit(50)
    if name:
        q = q.where(ModelVersion.name == name)
    return {"items": [_model_summary(m) for m in db.scalars(q)]}


@router.get("/models/{model_id}/metrics")
def model_metrics(model_id: uuid.UUID, db: Session = Depends(get_db), _=Depends(require_admin)):
    from app.models.ml import ModelVersion

    m = db.get(ModelVersion, model_id)
    if m is None:
        raise not_found("Model")
    return plain({**_model_summary(m), "metrics": m.metrics, "params": m.params, "data_summary": m.data_summary})


@router.post("/models/{name}/train")
def train_model(name: Literal["recommender", "demand", "budget"], db: Session = Depends(get_db), admin=Depends(require_admin)):
    from app.ml.training.pipelines import SKLEARN_AVAILABLE
    from app.tasks.runner import run_pipeline

    if name != "budget" and not SKLEARN_AVAILABLE:
        raise AppError(503, "training_unavailable",
                       "This server doesn't include the training libraries. Run `python -m app.worker` "
                       "from a machine with requirements.txt installed; the new candidate will appear here for approval.")
    audit(db, admin.id, "model.train", name)
    db.commit()
    return run_pipeline(f"ml.train_{name}", "admin")
