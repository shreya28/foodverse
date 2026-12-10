"""Scheduled (weekly) retraining. New versions are candidates; promotion always needs an admin.
Models are never retrained per interaction: feedback flows into features via events, and the next
scheduled run learns from it."""

import importlib.util

from sqlalchemy.orm import Session

from app.tasks.registry import pipeline

WEEK = 7 * 24 * 60

# scikit-learn is a training-only dependency. The Vercel API function does not install it (size
# limit); inference reads stored NumPy artefacts. Where it's missing, the recommender and demand
# training pipelines are not registered; run them with `python -m app.worker` from a machine
# with requirements.txt installed. The budget model needs only NumPy and is always available.
SKLEARN_AVAILABLE = importlib.util.find_spec("sklearn") is not None


def _when_sklearn(fn):
    return fn if SKLEARN_AVAILABLE else (lambda *args, **kwargs: (lambda f: f))


@_when_sklearn(pipeline)("ml.train_recommender", "Train + evaluate the hybrid recommender; propose promotion if better", every_minutes=WEEK, max_attempts=2, stage="ml")
def train_recommender(db: Session) -> dict:
    from app.ml.training.recommender import train

    return train(db)


@_when_sklearn(pipeline)("ml.train_demand", "Train + evaluate the demand forecaster (synthetic history)", every_minutes=WEEK, max_attempts=2, stage="ml")
def train_demand(db: Session) -> dict:
    from app.ml.forecasting.demand import train

    out = train(db)
    return {k: v for k, v in out.items() if k != "metrics"} | {"mae": out["metrics"]["model"]["mae"]}


@pipeline("ml.train_budget", "Fit + backtest the budget forecaster (synthetic spending)", every_minutes=WEEK, max_attempts=2, stage="ml")
def train_budget(db: Session) -> dict:
    from app.ml.budget_prediction.forecast import train

    out = train(db)
    return {k: v for k, v in out.items() if k != "metrics"} | {"mae": out["metrics"]["model"]["mae"]}
