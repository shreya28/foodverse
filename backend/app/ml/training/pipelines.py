"""Scheduled (weekly) retraining. New versions are candidates; promotion always needs an admin.
Models are never retrained per interaction: feedback flows into features via events, and the next
scheduled run learns from it."""

from sqlalchemy.orm import Session

from app.tasks.registry import pipeline

WEEK = 7 * 24 * 60


@pipeline("ml.train_recommender", "Train + evaluate the hybrid recommender; propose promotion if better", every_minutes=WEEK, max_attempts=2, stage="ml")
def train_recommender(db: Session) -> dict:
    from app.ml.training.recommender import train

    return train(db)


@pipeline("ml.train_demand", "Train + evaluate the demand forecaster (synthetic history)", every_minutes=WEEK, max_attempts=2, stage="ml")
def train_demand(db: Session) -> dict:
    from app.ml.forecasting.demand import train

    out = train(db)
    return {k: v for k, v in out.items() if k != "metrics"} | {"mae": out["metrics"]["model"]["mae"]}


@pipeline("ml.train_budget", "Fit + backtest the budget forecaster (synthetic spending)", every_minutes=WEEK, max_attempts=2, stage="ml")
def train_budget(db: Session) -> dict:
    from app.ml.budget_prediction.forecast import train

    out = train(db)
    return {k: v for k, v in out.items() if k != "metrics"} | {"mae": out["metrics"]["model"]["mae"]}
