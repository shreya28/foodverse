"""Monitors with controlled, safe recovery.

Allowed automatically: run a delayed pipeline, process an event backlog, refresh stale aggregates,
retry failed runs (the runner's backoff), quarantine bad records, raise admin notifications.
Never automatic: schema migrations, deleting data, promoting models, changing permissions. Those
become ApprovalRequests or remediation suggestions for an administrator.
"""

from datetime import UTC, datetime, timedelta

import numpy as np
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.events import EventType, emit

PSI_WARN = 0.2  # population stability index above this = meaningful drift
MISSING_WARN = 0.3
EXPIRING_WITHIN = timedelta(minutes=30)


def notify_admins(db: Session, kind: str, title: str, body: str, dedupe_key: str) -> bool:
    from app.models import Notification

    res = db.execute(insert(Notification).values(
        user_id=None, audience="admin", kind=kind, title=title[:140], body=body[:400], dedupe_key=dedupe_key[:160],
    ).on_conflict_do_nothing(index_elements=["dedupe_key"]).returning(Notification.id))
    return res.scalar() is not None


def monitor_pipelines(db: Session) -> dict:
    """Detect failed, delayed and abandoned pipelines; recover what is safe; escalate the rest."""
    from app.models import PipelineRun
    from app.tasks.registry import PIPELINES, load_all

    load_all()
    now = datetime.now(UTC)
    actions: list[str] = []
    to_run: list[str] = []
    for name, spec in PIPELINES.items():
        if name == "monitor.pipelines":
            continue
        last = db.scalar(select(PipelineRun).where(PipelineRun.pipeline == name).order_by(PipelineRun.started_at.desc()).limit(1))
        if last is None:
            continue
        if last.status == "failed" and last.attempt >= spec.max_attempts:
            if notify_admins(db, "pipeline_failed", f"Pipeline {name} keeps failing",
                             f"{last.attempt} attempts failed. Last error: {last.error[:250]}", f"pipeline_failed:{last.id}"):
                actions.append(f"escalated {name}")
        elif last.status == "abandoned":
            notify_admins(db, "pipeline_abandoned", f"Pipeline {name} stopped mid-run",
                          "The run never reported back (instance stopped or timed out).", f"pipeline_abandoned:{last.id}")
        if spec.every_minutes and last.status != "failed":
            last_ok = db.scalar(select(PipelineRun.started_at).where(PipelineRun.pipeline == name, PipelineRun.status == "succeeded")
                                .order_by(PipelineRun.started_at.desc()).limit(1))
            limit = timedelta(minutes=max(3 * spec.every_minutes, 10))
            if last_ok is not None and now - last_ok > limit:
                to_run.append(name)
                actions.append(f"{name} delayed {int((now - last_ok).total_seconds() // 60)} min: running now")
    backlog = db.scalar(text("SELECT count(*) FROM events WHERE status = 'pending' AND occurred_at < now() - interval '10 minutes'")) or 0
    if backlog and "events.process" not in to_run:
        to_run.append("events.process")
        actions.append(f"{backlog} events waiting over 10 min: processing now")
    db.commit()
    from app.tasks.runner import run_pipeline

    results = [run_pipeline(n, "retry") for n in to_run]
    return {"actions": actions, "recovery_runs": [{"pipeline": r["pipeline"], "status": r["status"]} for r in results]}


# ------------------------------------------------------------------ feature drift


def _hist(values: np.ndarray, edges: np.ndarray) -> np.ndarray:
    counts, _ = np.histogram(np.clip(values, edges[0], edges[-1]), bins=edges)
    return counts


def psi(ref_counts: list[int], cur_counts: list[int]) -> float:
    r = np.asarray(ref_counts, dtype=float) + 0.5  # smoothing so empty bins don't explode
    c = np.asarray(cur_counts, dtype=float) + 0.5
    r, c = r / r.sum(), c / c.sum()
    return float(np.sum((c - r) * np.log(c / r)))


def feature_snapshot(db: Session) -> dict[str, list[float | None]]:
    """Current values of the model inputs that are monitored for drift."""
    users = db.execute(text("SELECT price_mean, n_interactions, spend_30d FROM features.user_features")).all()
    items = db.execute(text("SELECT price, popularity_7d, ctr_30d FROM features.item_features")).all()
    return {
        "user.price_mean": [u.price_mean for u in users],
        "user.n_interactions": [float(u.n_interactions) for u in users],
        "user.spend_30d": [u.spend_30d for u in users],
        "item.price": [i.price for i in items],
        "item.popularity_7d": [i.popularity_7d for i in items],
        "item.ctr_30d": [i.ctr_30d for i in items],
    }


def record_feature_stats(db: Session, role: str) -> dict:
    """Store a distribution snapshot. role='reference' is written when a model is trained."""
    from app.models import FeatureStat

    out = {}
    for feature, raw in feature_snapshot(db).items():
        vals = np.array([v for v in raw if v is not None], dtype=float)
        missing = 1 - len(vals) / len(raw) if raw else 1.0
        ref = db.scalar(select(FeatureStat).where(FeatureStat.feature == feature, FeatureStat.role == "reference")
                        .order_by(FeatureStat.computed_at.desc()).limit(1))
        if role == "reference" or ref is None:
            edges = np.unique(np.quantile(vals, np.linspace(0, 1, 11))) if len(vals) >= 5 else np.array([0.0, 1.0])
            if len(edges) < 2:
                edges = np.array([edges[0] - 0.5, edges[0] + 0.5]) if len(edges) else np.array([0.0, 1.0])
        else:
            edges = np.array(ref.histogram["edges"])
        counts = _hist(vals, edges).tolist() if len(vals) else [0] * (len(edges) - 1)
        drift = None
        if role == "current" and ref is not None and len(vals):
            drift = round(psi(ref.histogram["counts"], counts), 4)
        db.add(FeatureStat(feature=feature, role=role if ref is not None or role == "reference" else "reference",
                           n=len(raw), missing_rate=round(missing, 4),
                           mean=float(vals.mean()) if len(vals) else None, std=float(vals.std()) if len(vals) else None,
                           histogram={"edges": edges.tolist(), "counts": counts}, psi=drift))
        out[feature] = {"n": len(raw), "missing_rate": round(missing, 4), "psi": drift}
    return out


def monitor_features(db: Session) -> dict:
    stats = record_feature_stats(db, "current")
    alerts = []
    for f, s in stats.items():
        if s["psi"] is not None and s["psi"] > PSI_WARN:
            alerts.append(f"{f}: PSI {s['psi']}")
        if s["missing_rate"] > MISSING_WARN and s["n"] >= 5:
            alerts.append(f"{f}: {s['missing_rate']:.0%} missing")
    if alerts:
        day = datetime.now(UTC).date().isoformat()
        notify_admins(db, "feature_drift", "Model inputs have drifted",
                      "; ".join(alerts) + ". Recommendations may be less reliable; consider retraining (promotion needs approval).",
                      f"feature_drift:{day}")
    return {"features": stats, "alerts": alerts}


# ------------------------------------------------------------------ Last Call expiry


def last_call_expiry(db: Session) -> dict:
    """Emit SURPLUS_LISTING_EXPIRING once per listing in its last 30 minutes with stock left."""
    from app.models import SurplusListing
    from app.services.catalogue import reserved_quantities

    now = datetime.now(UTC)
    listings = db.scalars(select(SurplusListing).where(
        SurplusListing.status == "active", SurplusListing.collect_until > now, SurplusListing.collect_until <= now + EXPIRING_WITHIN
    )).all()
    taken = reserved_quantities(db, [lst.id for lst in listings])
    emitted = 0
    for lst in listings:
        left = lst.quantity_total - taken.get(lst.id, 0)
        if left <= 0:
            continue
        minutes = int((lst.collect_until - now).total_seconds() // 60)
        if emit(db, EventType.SURPLUS_LISTING_EXPIRING,
                {"listing_id": lst.id, "quantity": left, "price": float(lst.discounted_price), "minutes_left": minutes},
                entity_type="surplus_listing", entity_id=lst.id, dedupe_key=f"expiring:{lst.id}:{lst.collect_until.isoformat()}"):
            emitted += 1
    return {"checked": len(listings), "expiring_events": emitted}
