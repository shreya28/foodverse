"""Budget forecasting and unusual-spend detection (interpretable by design).

Month-end projection for one student:

    daily_rate = w * (recent_14d_mean + trend * remaining / 2) + (1 - w) * month_to_date_mean
    projected  = spent_so_far + daily_rate * days_remaining

`trend` is the least-squares slope of the last 28 days of spend (₹/day per day). The blend weight
`w` and the uncertainty scale are fitted on a SYNTHETIC backtest (simulated students), because
there is no real spending history to fit on. Unusual days use a robust z-score
(median / MAD) over the last 28 days, so one big day does not hide the next.

Every number in the response comes from the student's own Pocket records; the only learned values
are w and the uncertainty scale, and the response says they were fitted on synthetic data.
"""

import math
from datetime import date, timedelta

import numpy as np
from sklearn.linear_model import LinearRegression
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml import registry
from app.ml.evaluation.metrics import mae, rmse
from app.ml.synthetic import SEED, items_from_catalogue, simulate

ROBUST_Z = 3.5
W_GRID = [0.0, 0.2, 0.4, 0.5, 0.6, 0.8, 1.0]


def _trend(series: np.ndarray) -> float:
    if len(series) < 7 or not series.any():
        return 0.0
    x = np.arange(len(series)).reshape(-1, 1)
    return float(LinearRegression().fit(x, series).coef_[0])


def project(series_28d: np.ndarray, spent_mtd: float, day_of_month: int, days_remaining: int, w: float) -> tuple[float, dict]:
    mtd_rate = spent_mtd / max(day_of_month, 1)
    recent = float(series_28d[-14:].mean()) if len(series_28d) else mtd_rate
    slope = _trend(series_28d)
    rate = max(0.0, w * (recent + slope * days_remaining / 2) + (1 - w) * mtd_rate)
    return spent_mtd + rate * days_remaining, {"month_to_date_daily": round(mtd_rate, 2), "recent_14d_daily": round(recent, 2),
                                               "trend_per_day": round(slope, 2), "blended_daily": round(rate, 2)}


def unusual_days(series: np.ndarray, days: list[date]) -> list[dict]:
    nz = series[series > 0]
    if len(nz) < 5:
        return []
    med = float(np.median(nz))
    mad = float(np.median(np.abs(nz - med))) * 1.4826 or 1.0
    return [{"date": d.isoformat(), "amount": round(float(v), 2), "typical": round(med, 2), "robust_z": round((v - med) / mad, 1)}
            for d, v in zip(days, series, strict=True) if v > 0 and (v - med) / mad > ROBUST_Z]


def _synthetic_daily(db: Session, n_users: int = 300, days: int = 120) -> np.ndarray:
    from app.services.catalogue import load_items

    sim = simulate(items_from_catalogue(load_items(db)), n_users=n_users, days=days, seed=SEED + 1)
    idx = {u.id: i for i, u in enumerate(sim.users)}
    M = np.zeros((n_users, days + 2), dtype=np.float32)
    for e in sim.events:
        M[idx[e.user_id], min((e.at - sim.start).days, days + 1)] += e.price
    return M[:, :days]


def train(db: Session, n_users: int = 300) -> dict:
    """Backtest on synthetic students: at day 18 of 30-day windows, predict the remaining 12 days."""
    M = _synthetic_daily(db, n_users=n_users)
    cases = []
    for u in range(M.shape[0]):
        for start in (30, 60, 90):
            window = M[u, start:start + 30]
            hist = M[u, start - 10:start + 18]  # 28 days ending at the cut
            cases.append((hist, float(window[:18].sum()), float(window[18:].sum())))
    best_w, best_mae, grid = 0.0, math.inf, []
    val = cases[: len(cases) // 2]
    test = cases[len(cases) // 2:]
    yv = np.array([c[2] for c in val])
    for w in W_GRID:
        pv = np.array([project(h, s, 18, 12, w)[0] - s for h, s, _ in val])
        m = mae(yv, pv)
        grid.append({"w": w, "val_mae": round(m, 2)})
        if m < best_mae:
            best_w, best_mae = w, m
    yt = np.array([c[2] for c in test])
    model = np.array([project(h, s, 18, 12, best_w)[0] - s for h, s, _ in test])
    naive = np.array([s / 18 * 12 for _, s, _ in test])
    resid_sd = float(np.std(yt - model))
    # Anomaly detection check: inject known spikes into synthetic histories and see if they are caught.
    rng = np.random.default_rng(SEED)
    tp = fp = fn = 0
    n_spikes = min(400, len(test))
    for hist, _, _ in test[:n_spikes]:
        h = hist.copy()
        spike = int(rng.integers(0, len(h)))
        typical = float(np.median(h[h > 0])) if (h > 0).sum() else 100.0
        h[spike] = typical * 4 + 200
        flagged = {d["date"] for d in unusual_days(h, [date(2026, 1, 1) + timedelta(days=i) for i in range(len(h))])}
        truth = (date(2026, 1, 1) + timedelta(days=spike)).isoformat()
        tp += truth in flagged
        fn += truth not in flagged
        fp += len(flagged - {truth})
    metrics = {
        "model": {"mae": round(mae(yt, model), 2), "rmse": round(rmse(yt, model), 2)},
        "baselines": {"month_to_date_average": {"mae": round(mae(yt, naive), 2), "rmse": round(rmse(yt, naive), 2)}},
        "backtest": {"cases": len(test), "horizon_days": 12, "mean_actual_remaining": round(float(yt.mean()), 2), "grid": grid},
        "unusual_spend_detection": {"injected_spikes": n_spikes, "precision": round(tp / max(tp + fp, 1), 3), "recall": round(tp / max(tp + fn, 1), 3)},
    }
    summary = {"synthetic": True, "note": "Weights fitted and evaluated on SIMULATED spending; not real-world accuracy.",
               "seed": SEED + 1, "cases": len(cases)}
    mv = registry.register(db, "budget_forecast", params={"w": best_w, "residual_sd_12d": resid_sd, "robust_z": ROBUST_Z},
                           metrics=metrics, data_summary=summary, arrays={"params": np.array([best_w, resid_sd], dtype=np.float32)})
    proposal = registry.propose_promotion(db, mv, "mae", higher_is_better=False)
    return {"model_id": str(mv.id), "version": mv.version, "metrics": metrics, "promotion": proposal}


def forecast_for_user(db: Session, user_id, today: date) -> dict:
    tz = get_settings().timezone
    mv, art = registry.load_production(db, "budget_forecast")
    w, resid_sd = (float(art["params"][0]), float(art["params"][1])) if art is not None else (0.5, None)
    start = today - timedelta(days=27)
    rows = dict(db.execute(text("""SELECT (spent_at AT TIME ZONE :tz)::date AS d, sum(amount)::float FROM expenses
                                   WHERE user_id = :u AND (spent_at AT TIME ZONE :tz)::date BETWEEN :s AND :t GROUP BY 1"""),
                           {"tz": tz, "u": user_id, "s": start, "t": today}).all())
    days = [start + timedelta(days=i) for i in range(28)]
    series = np.array([rows.get(d, 0.0) for d in days], dtype=np.float32)
    month = today.replace(day=1)
    next_month = (month + timedelta(days=32)).replace(day=1)
    days_in_month = (next_month - month).days
    spent_mtd = float(db.execute(text("""SELECT coalesce(sum(amount), 0)::float FROM expenses WHERE user_id = :u
                                         AND (spent_at AT TIME ZONE :tz)::date BETWEEN :m AND :t"""),
                                 {"u": user_id, "tz": tz, "m": month, "t": today}).scalar())
    remaining = days_in_month - today.day
    projected, parts = project(series, spent_mtd, today.day, remaining, w)
    budget = db.execute(text("SELECT monthly_limit::float FROM budgets WHERE user_id = :u AND month = :m"), {"u": user_id, "m": month}).scalar()
    out: dict = {
        "month": month.isoformat(), "spent_so_far": round(spent_mtd, 2), "days_remaining": remaining,
        "projected_month_total": round(projected, 2), "components": parts, "budget": budget,
        "unusual_days": unusual_days(series, days),
        "model": {"version": mv.version if mv else None, "blend_weight": w,
                  "fitted_on": "simulated spending (synthetic)" if mv is None or mv.data_summary.get("synthetic") else "real data",
                  "status": "production" if mv else "default weights (no approved model yet)"},
    }
    if budget:
        sd = (resid_sd or parts["blended_daily"] * 3) * math.sqrt(max(remaining, 1) / 12)
        z = (budget - projected) / sd if sd > 0 else (math.inf if budget >= projected else -math.inf)
        p_over = 0.5 * math.erfc(z / math.sqrt(2)) if math.isfinite(z) else (0.0 if z > 0 else 1.0)
        out["likely_to_exceed"] = projected > budget
        out["probability_over_budget"] = round(p_over, 2)
        out["safe_daily_spend"] = round(max(0.0, (budget - spent_mtd) / max(remaining, 1)), 2)
    explanation = [
        f"You have spent ₹{spent_mtd:,.0f} so far this month (₹{parts['month_to_date_daily']:,.0f} a day on average).",
        f"Over the last 14 days you averaged ₹{parts['recent_14d_daily']:,.0f} a day"
        + (f", and spending is {'rising' if parts['trend_per_day'] > 0 else 'falling'} by about ₹{abs(parts['trend_per_day']):,.0f} a day each day."
           if abs(parts["trend_per_day"]) >= 1 else "."),
        f"At a blended ₹{parts['blended_daily']:,.0f} a day, you'd spend about ₹{projected:,.0f} by the end of the month.",
    ]
    if budget:
        explanation.append(f"Your budget is ₹{budget:,.0f}: to stay within it, keep to about ₹{out['safe_daily_spend']:,.0f} a day.")
    out["explanation"] = explanation
    return out
