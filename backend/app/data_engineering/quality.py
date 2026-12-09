"""Data quality monitor: rule-based checks over the operational layer and the pipelines' inputs.

Each check returns pass / warn / fail with the measured value, its threshold, and a remediation
suggestion. The monitor only reports: it never edits or deletes data. Results are stored in
analytics.data_quality_results and summarised in the admin dashboard.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.data_engineering.contracts import SOURCES


@dataclass
class Check:
    dataset: str
    name: str
    status: str
    metric: float | None
    threshold: float | None
    details: str
    remediation: str = ""


def _status(value: float, warn: float, fail: float | None = None) -> str:
    if fail is not None and value > fail:
        return "fail"
    return "warn" if value > warn else "pass"


def check_nutrition_coverage(db: Session) -> Check:
    total = db.scalar(text("SELECT count(*) FROM food_items")) or 0
    missing = db.scalar(text("SELECT count(*) FROM food_items fi LEFT JOIN nutrition_information n ON n.food_item_id = fi.id WHERE n.id IS NULL")) or 0
    rate = missing / total if total else 0.0
    return Check("food_items", "nutrition_missing_rate", _status(rate, 0.0, 0.2), rate, 0.0,
                 f"{missing} of {total} dishes have no nutrition record.",
                 "Ingest nutrition for these dishes; NutriLens shows them as 'no data' until then." if missing else "")


def check_macro_plausibility(db: Session) -> Check:
    rows = db.execute(text("""SELECT fi.name, n.calories, n.protein_g, n.carbs_g, n.fat_g FROM nutrition_information n
                              JOIN food_items fi ON fi.id = n.food_item_id""")).all()
    bad = [r.name for r in rows if r.calories and abs((4 * r.protein_g + 4 * r.carbs_g + 9 * r.fat_g) - r.calories) / r.calories > 0.35]
    rate = len(bad) / len(rows) if rows else 0.0
    return Check("nutrition_information", "macro_energy_mismatch_rate", _status(rate, 0.05, 0.25), rate, 0.05,
                 f"{len(bad)} dishes where 4P+4C+9F differs from stated calories by more than 35%" + (f": {', '.join(bad[:5])}" if bad else "."),
                 "Re-check these nutrition estimates at the source before marking any as verified." if bad else "")


def check_price_outliers(db: Session) -> Check:
    rows = db.execute(text("""
        SELECT name, category, price, (price - avg(price) OVER w) / nullif(stddev_pop(price) OVER w, 0) AS z
        FROM food_items WINDOW w AS (PARTITION BY category)""")).all()
    out = [f"{r.name} (₹{r.price:.0f}, z={r.z:.1f})" for r in rows if r.z is not None and abs(r.z) > 3]
    return Check("food_items", "price_outliers_z3", "warn" if out else "pass", float(len(out)), 0.0,
                 f"{len(out)} dishes priced more than 3 standard deviations from their category mean" + (f": {'; '.join(out[:5])}" if out else "."),
                 "Confirm these prices; a unit or typing error would distort budget recommendations." if out else "")


def check_duplicates(db: Session) -> Check:
    n = db.scalar(text("""SELECT count(*) FROM (SELECT restaurant_id, lower(name) FROM food_items
                          GROUP BY 1, 2 HAVING count(*) > 1) d""")) or 0
    return Check("food_items", "duplicate_dishes", "fail" if n else "pass", float(n), 0.0,
                 f"{n} restaurant/name pairs appear more than once.",
                 "Merge the duplicates; recommendations would otherwise show the same dish twice." if n else "")


def check_catalogue_freshness(db: Session) -> Check:
    from app.models import IngestedRecord

    src = SOURCES["catalogue.food_items"]
    last = db.scalar(select(func.max(IngestedRecord.last_seen_at)).where(IngestedRecord.source == src.name))
    if last is None:
        return Check("food_items", "catalogue_freshness_hours", "warn", None, float(src.freshness_hours),
                     "The catalogue has never been confirmed by an ingestion run.", "Run the ingest.catalogue pipeline.")
    age = (datetime.now(UTC) - last).total_seconds() / 3600
    return Check("food_items", "catalogue_freshness_hours", _status(age, src.freshness_hours), round(age, 1), float(src.freshness_hours),
                 f"Last confirmed {age:.1f} hours ago.", "Run the ingest.catalogue pipeline." if age > src.freshness_hours else "")


def check_stale_listings(db: Session) -> Check:
    n = db.scalar(text("SELECT count(*) FROM surplus_listings WHERE status = 'active' AND collect_until < now() - interval '1 day'")) or 0
    return Check("surplus_listings", "active_but_expired", "warn" if n else "pass", float(n), 0.0,
                 f"{n} listings are still 'active' more than a day after their collection window closed. "
                 "They are already hidden from students at read time.",
                 "Withdraw or archive these listings (needs an administrator: no automatic edits)." if n else "")


def check_future_expenses(db: Session) -> Check:
    n = db.scalar(text("SELECT count(*) FROM expenses WHERE spent_at > now() + interval '1 day'")) or 0
    return Check("expenses", "future_dated", "warn" if n else "pass", float(n), 0.0,
                 f"{n} expenses are dated more than a day in the future.",
                 "These skew budget forecasts; ask the student to correct the date." if n else "")


def check_event_backlog(db: Session) -> Check:
    oldest = db.scalar(text("SELECT min(occurred_at) FROM events WHERE status IN ('pending','failed')"))
    age = (datetime.now(UTC) - oldest).total_seconds() / 60 if oldest else 0.0
    return Check("events", "oldest_unprocessed_minutes", _status(age, 15, 120), round(age, 1), 15.0,
                 f"Oldest unprocessed event is {age:.0f} minutes old." if oldest else "No unprocessed events.",
                 "The pipeline monitor will run events.process; if it keeps failing, check quarantined events." if age > 15 else "")


def check_quarantine(db: Session) -> Check:
    q_events = db.scalar(text("SELECT count(*) FROM events WHERE status = 'quarantined'")) or 0
    q_records = db.scalar(text("SELECT count(*) FROM ingest.quarantined_records WHERE status = 'open'")) or 0
    n = q_events + q_records
    return Check("ingestion", "quarantined_open", "warn" if n else "pass", float(n), 0.0,
                 f"{q_records} ingested records and {q_events} events are quarantined.",
                 "Review them in the admin dashboard; fix the source or the contract, then reprocess." if n else "")


def check_schema_changes(db: Session) -> Check:
    rows = db.execute(text("SELECT source, field, change, breaking FROM ingest.schema_observations WHERE status = 'pending'")).all()
    breaking = [r for r in rows if r.breaking]
    status = "fail" if breaking else ("warn" if rows else "pass")
    return Check("ingestion", "schema_changes_pending", status, float(len(rows)), 0.0,
                 f"{len(rows)} unreviewed schema differences ({len(breaking)} breaking)" +
                 (": " + ", ".join(f"{r.source}.{r.field} ({r.change})" for r in rows[:5]) if rows else "."),
                 "Review in the admin dashboard. Accepting a new field only stops the warning; database "
                 "migrations are never applied automatically." if rows else "")


CHECKS: list[Callable[[Session], Check]] = [
    check_nutrition_coverage, check_macro_plausibility, check_price_outliers, check_duplicates, check_catalogue_freshness,
    check_stale_listings, check_future_expenses, check_event_backlog, check_quarantine, check_schema_changes,
]


def run_checks(db: Session) -> dict:
    from app.models import DataQualityResult

    run_id = uuid.uuid4()
    results = []
    for fn in CHECKS:
        try:
            with db.begin_nested():
                c = fn(db)
        except Exception as exc:  # a broken check is itself a finding
            c = Check("monitor", fn.__name__, "fail", None, None, f"check errored: {type(exc).__name__}", "Fix the check.")
        db.add(DataQualityResult(run_id=run_id, dataset=c.dataset, check=c.name, status=c.status, metric=c.metric,
                                 threshold=c.threshold, details=c.details, remediation=c.remediation))
        results.append(c)
    # Keep 14 days of history.
    db.execute(text("DELETE FROM analytics.data_quality_results WHERE checked_at < :cut"), {"cut": datetime.now(UTC) - timedelta(days=14)})
    counts = {s: sum(1 for c in results if c.status == s) for s in ("pass", "warn", "fail")}
    return {"run_id": str(run_id), **counts}


def latest_report(db: Session) -> dict:
    from app.models import DataQualityResult

    run_id = db.scalar(select(DataQualityResult.run_id).order_by(DataQualityResult.checked_at.desc()).limit(1))
    if run_id is None:
        return {"run_id": None, "checks": []}
    rows = db.scalars(select(DataQualityResult).where(DataQualityResult.run_id == run_id).order_by(DataQualityResult.dataset)).all()
    return {
        "run_id": str(run_id), "checked_at": rows[0].checked_at.isoformat() if rows else None,
        "summary": {s: sum(1 for r in rows if r.status == s) for s in ("pass", "warn", "fail")},
        "checks": [{"dataset": r.dataset, "check": r.check, "status": r.status, "metric": r.metric, "threshold": r.threshold,
                    "details": r.details, "remediation": r.remediation} for r in rows],
    }
