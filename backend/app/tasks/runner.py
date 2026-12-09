import logging
import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.core import database
from app.tasks.registry import PIPELINES, load_all

log = logging.getLogger("foodverse.pipelines")

STALE_AFTER = timedelta(minutes=30)  # a "running" row older than this belongs to a crashed invocation


def _now() -> datetime:
    return datetime.now(UTC)


def run_pipeline(name: str, trigger: str, *, attempt: int = 1, retry_of: uuid.UUID | None = None) -> dict:
    """Run one pipeline now. Returns the run summary; never raises for pipeline errors."""
    from app.models import PipelineRun

    load_all()
    spec = PIPELINES.get(name)
    if spec is None:
        raise KeyError(name)

    lock_db = database.SessionLocal()
    try:
        got = lock_db.execute(text("select pg_try_advisory_lock(hashtext(:n))"), {"n": f"pipeline:{name}"}).scalar()
        if not got:
            return {"pipeline": name, "status": "skipped", "reason": "already running"}

        meta = database.SessionLocal()
        run = PipelineRun(pipeline=name, trigger=trigger, attempt=attempt, retry_of=retry_of, status="running")
        meta.add(run)
        meta.commit()

        started = time.perf_counter()
        work = database.SessionLocal()
        try:
            stats = spec.fn(work) or {}
            work.commit()
            run.status, run.stats, run.error = "succeeded", stats, ""
        except Exception as exc:
            work.rollback()
            run.status, run.error = "failed", f"{type(exc).__name__}: {exc}"[:500]
            log.warning("pipeline %s failed on attempt %s: %s", name, attempt, type(exc).__name__)
        finally:
            work.close()
        run.finished_at = _now()
        run.duration_ms = int((time.perf_counter() - started) * 1000)
        meta.commit()
        summary = {"pipeline": name, "run_id": str(run.id), "status": run.status, "attempt": attempt,
                   "duration_ms": run.duration_ms, "stats": run.stats, "error": run.error}
        meta.close()
        return summary
    finally:
        lock_db.execute(text("select pg_advisory_unlock(hashtext(:n))"), {"n": f"pipeline:{name}"})
        lock_db.close()


def retry_run(run_id: uuid.UUID, trigger: str = "retry") -> dict:
    from app.models import PipelineRun

    db = database.SessionLocal()
    try:
        run = db.get(PipelineRun, run_id)
        if run is None or run.status not in ("failed", "abandoned"):
            return {"status": "not_retryable"}
        name, attempt = run.pipeline, run.attempt + 1
    finally:
        db.close()
    return run_pipeline(name, trigger, attempt=attempt, retry_of=run_id)


def _mark_stale(db: Session) -> int:
    from app.models import PipelineRun

    res = db.execute(
        update(PipelineRun)
        .where(PipelineRun.status == "running", PipelineRun.started_at < _now() - STALE_AFTER)
        .values(status="abandoned", finished_at=_now(), error="no result: the worker stopped before finishing")
    )
    db.commit()
    return res.rowcount


def due(db: Session) -> list[tuple[str, str, int, uuid.UUID | None]]:
    """(pipeline, trigger, attempt, retry_of) for every scheduled run or automatic retry that is due."""
    from app.models import PipelineRun

    load_all()
    out = []
    now = _now()
    for name, spec in PIPELINES.items():
        last = db.scalar(select(PipelineRun).where(PipelineRun.pipeline == name).order_by(PipelineRun.started_at.desc()).limit(1))
        if last is not None and last.status == "failed" and last.attempt < spec.max_attempts:
            # Safe recovery: retry with exponential backoff (2, 4, 8... minutes).
            if (last.finished_at or now) + timedelta(minutes=2 ** last.attempt) <= now:
                out.append((name, "retry", last.attempt + 1, last.id))
            continue
        if spec.every_minutes and (last is None or last.started_at + timedelta(minutes=spec.every_minutes) <= now):
            out.append((name, "schedule", 1, None))
    return out


def tick(trigger_label: str = "schedule", only: set[str] | None = None) -> dict:
    """One scheduler pass: clear stale runs, then run every due pipeline (and due retries)."""
    db = database.SessionLocal()
    try:
        stale = _mark_stale(db)
        todo = [d for d in due(db) if only is None or d[0] in only]
    finally:
        db.close()
    results = [run_pipeline(n, trig, attempt=a, retry_of=r) for n, trig, a, r in todo]
    return {"stale_marked": stale, "ran": results, "at": _now().isoformat()}


def pipeline_overview(db: Session) -> list[dict]:
    """Latest state of every registered pipeline, for the admin dashboard."""
    from app.models import PipelineRun

    load_all()
    out = []
    for name, spec in sorted(PIPELINES.items()):
        last = db.scalar(select(PipelineRun).where(PipelineRun.pipeline == name).order_by(PipelineRun.started_at.desc()).limit(1))
        since = _now() - timedelta(days=7)
        counts = dict(db.execute(
            select(PipelineRun.status, func.count()).where(PipelineRun.pipeline == name, PipelineRun.started_at >= since)
            .group_by(PipelineRun.status)
        ).all())
        health = "never_run"
        if last is not None:
            health = {"succeeded": "healthy", "running": "running"}.get(last.status, "failing")
            if last.status == "failed" and last.attempt >= spec.max_attempts:
                health = "needs_attention"  # automatic retries exhausted: a person must look
        out.append({
            "pipeline": name, "description": spec.description, "stage": spec.stage,
            "every_minutes": spec.every_minutes, "max_attempts": spec.max_attempts, "health": health,
            "last_run": None if last is None else {
                "id": str(last.id), "status": last.status, "trigger": last.trigger, "attempt": last.attempt,
                "started_at": last.started_at.isoformat(), "duration_ms": last.duration_ms,
                "stats": last.stats, "error": last.error,
            },
            "runs_7d": counts,
        })
    return out
