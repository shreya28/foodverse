"""Food demand forecasting: orders per cuisine per hour (IST).

Model: scikit-learn HistGradientBoostingRegressor (Poisson loss) on calendar and lag features:
hour of day, day of week, cuisine, demand in the same hour 1 day and 7 days earlier, and the
trailing 7-day mean for that cuisine and hour.

History: there is no real order history yet, so training uses the SYNTHETIC simulation (stored in
analytics.item_demand_hourly with is_synthetic = true). Real demand rows are kept separately and
will replace the synthetic ones as they accumulate. Every forecast response says which it used.

Evaluation: the last 14 days are held out. Baselines: seasonal naive (same hour last week) and the
historical mean for (cuisine, weekday, hour). Metrics: MAE and RMSE in orders per hour.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.data_engineering.contracts import CUISINES
from app.ml import registry
from app.ml.evaluation.metrics import mae, rmse
from app.ml.synthetic import SEED, items_from_catalogue, simulate

HOLDOUT_DAYS = 14
IST = ZoneInfo("Asia/Kolkata")


def store_synthetic_history(db: Session, n_users: int = 400, days: int = 120) -> int:
    """(Re)write the synthetic demand history (orders per dish per hour) from the simulation."""
    from app.services.catalogue import load_items

    items = load_items(db)
    sim = simulate(items_from_catalogue(items), n_users=n_users, days=days)
    cuisine = {str(i.id): i.cuisine for i in items}
    counts: dict[tuple, int] = {}
    for e in sim.events:
        key = (e.at.replace(minute=0, second=0, microsecond=0), e.item_id)
        counts[key] = counts.get(key, 0) + 1
    db.execute(text("DELETE FROM analytics.item_demand_hourly WHERE is_synthetic"))
    rows = [{"b": b, "i": i, "c": cuisine[i], "n": n} for (b, i), n in counts.items()]
    for k in range(0, len(rows), 5000):
        db.execute(text("""INSERT INTO analytics.item_demand_hourly (bucket, food_item_id, cuisine, views, saves, shown, selected, purchases, is_synthetic)
                           VALUES (:b, CAST(:i AS uuid), :c, 0, 0, 0, 0, :n, true)"""), rows[k:k + 5000])
    return len(rows)


def load_series(db: Session, synthetic: bool) -> tuple[np.ndarray, list[datetime]]:
    """Dense matrix [hour index, cuisine] of orders, from the first to the last stored hour."""
    rows = db.execute(text("""SELECT bucket, cuisine, sum(purchases + selected) AS n FROM analytics.item_demand_hourly
                              WHERE is_synthetic = :s GROUP BY bucket, cuisine ORDER BY bucket"""), {"s": synthetic}).all()
    if not rows:
        return np.zeros((0, len(CUISINES))), []
    start = rows[0].bucket.astimezone(IST)
    end = rows[-1].bucket.astimezone(IST)
    hours = int((end - start).total_seconds() // 3600) + 1
    Y = np.zeros((hours, len(CUISINES)), dtype=np.float32)
    for r in rows:
        Y[int((r.bucket.astimezone(IST) - start).total_seconds() // 3600), CUISINES.index(r.cuisine)] = float(r.n)
    return Y, [start + timedelta(hours=h) for h in range(hours)]


def _features(Y: np.ndarray, times: list[datetime], t: int, c: int) -> list[float]:
    ts = times[t]
    lag24 = Y[t - 24, c] if t >= 24 else 0.0
    lag168 = Y[t - 168, c] if t >= 168 else 0.0
    same_hour = [Y[t - 24 * d, c] for d in range(1, 8) if t - 24 * d >= 0]
    onehot = [1.0 if i == c else 0.0 for i in range(len(CUISINES))]
    return [ts.hour, ts.weekday(), float(lag24), float(lag168), float(np.mean(same_hour)) if same_hour else 0.0, *onehot]


def _dataset(Y, times, t_from, t_to):
    X, y = [], []
    for t in range(max(t_from, 168), t_to):
        for c in range(Y.shape[1]):
            X.append(_features(Y, times, t, c))
            y.append(Y[t, c])
    return np.array(X, dtype=np.float32), np.array(y, dtype=np.float32)


def train(db: Session, refresh_synthetic: bool = True) -> dict:
    # One OpenMP thread: on small data, thread start-up costs far more than it saves (80 s -> 1.5 s here).
    from threadpoolctl import threadpool_limits  # ships with scikit-learn; training only

    with threadpool_limits(1):
        return _train(db, refresh_synthetic)


def _train(db: Session, refresh_synthetic: bool) -> dict:
    from sklearn.ensemble import HistGradientBoostingRegressor  # training only
    if refresh_synthetic:
        store_synthetic_history(db)
    Y, times = load_series(db, synthetic=True)
    if len(times) < 24 * 30:
        raise ValueError("not enough demand history to train (need 30 days)")
    cut = len(times) - 24 * HOLDOUT_DAYS
    Xtr, ytr = _dataset(Y, times, 0, cut)
    Xte, yte = _dataset(Y, times, cut, len(times))
    model = HistGradientBoostingRegressor(loss="poisson", max_iter=300, learning_rate=0.06, max_leaf_nodes=31,
                                          categorical_features=[1], random_state=SEED)
    model.fit(Xtr, ytr)
    pred = np.clip(model.predict(Xte), 0, None)
    naive = Xte[:, 3]  # same hour last week
    hist_mean = _historical_mean(Y, times, cut, Xte)
    resid = yte - pred
    metrics = {
        "model": {"mae": round(mae(yte, pred), 4), "rmse": round(rmse(yte, pred), 4)},
        "baselines": {
            "seasonal_naive_7d": {"mae": round(mae(yte, naive), 4), "rmse": round(rmse(yte, naive), 4)},
            "historical_mean_cuisine_weekday_hour": {"mae": round(mae(yte, hist_mean), 4), "rmse": round(rmse(yte, hist_mean), 4)},
        },
        "holdout": {"days": HOLDOUT_DAYS, "points": int(len(yte)), "mean_actual": round(float(yte.mean()), 4)},
    }
    lo, hi = np.quantile(resid, [0.1, 0.9])
    # The fitted trees are not stored (no pickles). The artefact holds the in-sample predictions
    # grid for the next 7 days, computed now from the full history, plus residual quantiles.
    model.fit(*_dataset(Y, times, 0, len(times)))
    horizon = 24 * 7
    Yext = np.vstack([Y, np.zeros((horizon, Y.shape[1]), dtype=np.float32)])
    text_ = [times[-1] + timedelta(hours=h) for h in range(1, horizon + 1)]
    all_times = times + text_
    fc = np.zeros((horizon, Y.shape[1]), dtype=np.float32)
    for h in range(horizon):
        t = len(times) + h
        feats = np.array([_features(Yext, all_times, t, c) for c in range(Y.shape[1])], dtype=np.float32)
        fc[h] = np.clip(model.predict(feats), 0, None)
        Yext[t] = fc[h]  # recursive: later lags use earlier forecasts
    summary = {"synthetic": True, "note": "Trained and evaluated on SIMULATED demand; not real-world accuracy.",
               "seed": SEED, "history_hours": len(times), "holdout_days": HOLDOUT_DAYS}
    mv = registry.register(
        db, "demand_forecast", params={"model": "HistGradientBoostingRegressor(poisson)", "features": ["hour", "weekday", "lag24", "lag168", "mean_same_hour_7d", "cuisine"],
                                       "interval": "10th-90th percentile of holdout residuals"},
        metrics=metrics, data_summary=summary,
        arrays={"start": np.array([text_[0].isoformat()]), "cuisines": np.array(CUISINES), "forecast": fc,
                "interval": np.array([lo, hi], dtype=np.float32)},
    )
    proposal = registry.propose_promotion(db, mv, "mae", higher_is_better=False)
    return {"model_id": str(mv.id), "version": mv.version, "metrics": metrics, "promotion": proposal}


def _historical_mean(Y, times, cut, Xte) -> np.ndarray:
    sums: dict[tuple, list] = {}
    for t in range(cut):
        for c in range(Y.shape[1]):
            sums.setdefault((c, times[t].weekday(), times[t].hour), []).append(Y[t, c])
    out = []
    for row in Xte:
        c = int(np.argmax(row[5:]))
        out.append(float(np.mean(sums.get((c, int(row[1]), int(row[0])), [0.0]))))
    return np.array(out, dtype=np.float32)


def forecast(db: Session, cuisine: str | None, hours: int) -> dict:
    mv, art = registry.load_production(db, "demand_forecast")
    if mv is None:
        return {"available": False, "reason": "No demand forecasting model has been approved for production yet."}
    start = datetime.fromisoformat(str(art["start"][0]))
    now = datetime.now(IST).replace(minute=0, second=0, microsecond=0)
    offset = max(0, int((now - start).total_seconds() // 3600))
    fc, cuisines = art["forecast"], [str(c) for c in art["cuisines"]]
    lo, hi = (float(x) for x in art["interval"])
    end = min(len(fc), offset + hours)
    if offset >= len(fc):
        return {"available": False, "reason": "The production forecast has expired; retrain the demand model."}
    cols = [cuisines.index(cuisine)] if cuisine else range(len(cuisines))
    series = []
    for c in cols:
        pts = [{"hour": (start + timedelta(hours=h)).isoformat(), "orders": round(float(fc[h, c]), 2),
                "low": round(max(0.0, float(fc[h, c]) + lo), 2), "high": round(float(fc[h, c]) + hi, 2)} for h in range(offset, end)]
        series.append({"cuisine": cuisines[c], "total": round(sum(p["orders"] for p in pts), 1), "points": pts})
    series.sort(key=lambda s: -s["total"])
    return {"available": True, "model_version": mv.version, "synthetic": bool(mv.data_summary.get("synthetic")),
            "label": "Forecast from simulated demand history (demo): not a prediction of real orders.",
            "metrics": mv.metrics.get("model"), "series": series}
