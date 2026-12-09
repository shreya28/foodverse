"""Administrator API. Every route requires an admin account; every write is audit-logged."""

import hmac

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.admin import audit, require_admin
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError, not_found
from app.tasks import runner
from app.tasks.registry import PIPELINES, load_all

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])
internal = APIRouter(prefix="/api/v1/internal", tags=["internal"], include_in_schema=False)


@router.get("/pipeline-status")
def pipeline_status(db: Session = Depends(get_db), _=Depends(require_admin)):
    from app.models import Event

    events = dict(db.execute(select(Event.status, func.count()).group_by(Event.status)).all())
    return {"pipelines": runner.pipeline_overview(db), "events": events}


@router.get("/pipelines/{pipeline_id}/runs")
def pipeline_runs(
    pipeline_id: str,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status: str | None = Query(None, pattern="^(running|succeeded|failed|abandoned)$"),
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    from app.models import PipelineRun

    q = select(PipelineRun).where(PipelineRun.pipeline == pipeline_id)
    if status:
        q = q.where(PipelineRun.status == status)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(PipelineRun.started_at.desc()).limit(limit).offset(offset)).all()
    return {
        "total": total, "limit": limit, "offset": offset,
        "items": [{"id": str(r.id), "status": r.status, "trigger": r.trigger, "attempt": r.attempt,
                   "started_at": r.started_at.isoformat(), "duration_ms": r.duration_ms, "stats": r.stats, "error": r.error}
                  for r in rows],
    }


@router.post("/pipelines/{pipeline_id}/run")
def run_now(pipeline_id: str, db: Session = Depends(get_db), admin=Depends(require_admin)):
    load_all()
    if pipeline_id not in PIPELINES:
        raise not_found("Pipeline")
    audit(db, admin.id, "pipeline.run", pipeline_id)
    db.commit()
    return runner.run_pipeline(pipeline_id, "admin")


@router.post("/pipelines/{pipeline_id}/retry")
def retry(pipeline_id: str, db: Session = Depends(get_db), admin=Depends(require_admin)):
    """Retry the most recent failed or abandoned run of this pipeline."""
    from app.models import PipelineRun

    last = db.scalar(
        select(PipelineRun).where(PipelineRun.pipeline == pipeline_id).order_by(PipelineRun.started_at.desc()).limit(1)
    )
    if last is None or last.status not in ("failed", "abandoned"):
        raise AppError(409, "nothing_to_retry", "The latest run of this pipeline did not fail.")
    audit(db, admin.id, "pipeline.retry", pipeline_id, run_id=str(last.id))
    db.commit()
    return runner.retry_run(last.id, trigger="admin")


@router.get("/audit")
def audit_log(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(get_db), _=Depends(require_admin)):
    from app.models import AdminAuditLog

    rows = db.scalars(select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(limit).offset(offset)).all()
    return {"items": [{"id": str(r.id), "actor_id": str(r.actor_id) if r.actor_id else None, "action": r.action,
                       "target": r.target, "details": r.details, "created_at": r.created_at.isoformat()} for r in rows]}


@router.get("/events/summary")
def events_summary(db: Session = Depends(get_db), _=Depends(require_admin)):
    """Counts by type and status. Aggregates only: no per-student rows leave this endpoint."""
    from app.models import Event

    rows = db.execute(select(Event.type, Event.status, func.count()).group_by(Event.type, Event.status)).all()
    out: dict[str, dict[str, int]] = {}
    for t, s, n in rows:
        out.setdefault(t, {})[s] = n
    return {"by_type": out}


@internal.get("/cron")
def cron(request: Request):
    """Called by Vercel Cron with `Authorization: Bearer $CRON_SECRET`. Disabled without a secret."""
    secret = get_settings().cron_secret
    if not secret:
        raise AppError(404, "not_found", "Not found.")
    given = request.headers.get("authorization", "")
    if not hmac.compare_digest(given.encode(), f"Bearer {secret}".encode()):
        raise AppError(401, "unauthenticated", "Bad cron credentials.")
    return runner.tick()
