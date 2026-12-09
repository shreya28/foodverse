"""Inference: personalised ML scores for one student from the production recommender.

Returns per-item scores and the factors behind them. Callers (the rule engine's `rank()`, the
/api/v1/ml/recommendations endpoint, the agents) still apply every hard constraint first.
"""

import uuid
from dataclasses import dataclass

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.data_engineering.aggregates import WEIGHTS
from app.ml import registry
from app.ml.recommendation.model import declared_vector, score_user


@dataclass
class MlScores:
    model_version: str
    scores: dict[uuid.UUID, float]
    factors: dict[uuid.UUID, dict[str, float]]
    history_items: int
    cold_start: bool


def user_history(db: Session, user_id: uuid.UUID) -> dict[str, float]:
    expr = " + ".join(f"{w} * {c}" for c, w in WEIGHTS.items())
    rows = db.execute(text(f"SELECT food_item_id::text AS i, {expr} AS w FROM features.user_item_interactions WHERE user_id = :u"),
                      {"u": user_id}).all()
    return {r.i: float(r.w) for r in rows if r.w > 0}


def scores_for(db: Session, user_id: uuid.UUID, declared_cuisines: list[str], declared_flavours: list[str]) -> MlScores | None:
    mv, art = registry.load_production(db, "recommender")
    if mv is None:
        return None
    item_ids = [str(x) for x in art["item_ids"]]
    hist = user_history(db, user_id)
    h = np.array([np.log1p(hist.get(i, 0.0)) for i in item_ids], dtype=np.float32)
    declared = declared_vector(declared_cuisines, declared_flavours, art["item_vecs"].shape[1])
    sc = score_user(h, art["item_vecs"], art["sim"], art["pop"], mv.params["weights"], declared=declared,
                    declared_weight=mv.params.get("declared_weight", 2.0))
    scores, factors = {}, {}
    for k, iid in enumerate(item_ids):
        u = uuid.UUID(iid)
        scores[u] = float(sc.ml[k])
        factors[u] = {"content_match": round(float(sc.content[k]), 3), "similar_students": round(float(sc.cf[k]), 3),
                      "popularity": round(float(sc.popularity[k]), 3)}
    n = int((h > 0).sum())
    return MlScores(model_version=f"recommender-{mv.version}", scores=scores, factors=factors, history_items=n, cold_start=n < 3)


def factor_reason(f: dict[str, float], cold_start: bool) -> str | None:
    """One plain-language reason for the strongest learned factor (never shown as a number)."""
    if not cold_start and f["similar_students"] >= 0.6:
        return "Students with similar tastes often pick this"
    if f["content_match"] >= 0.75:
        return "Close to what you usually enjoy" if not cold_start else "Matches the tastes in your Food DNA"
    return None
