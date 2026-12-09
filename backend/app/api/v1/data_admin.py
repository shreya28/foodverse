"""Admin API for data engineering: quality reports, sources and contracts, ingestion, quarantine,
schema-change review, approvals and admin notifications."""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.admin import audit, require_admin
from app.core.approvals import decide
from app.core.database import get_db
from app.core.errors import AppError, not_found
from app.core.security import current_user
from app.data_engineering import ingestion, quality
from app.data_engineering.contracts import SOURCES

router = APIRouter(prefix="/api/v1/admin", tags=["admin: data"])


@router.get("/data-quality")
def data_quality(db: Session = Depends(get_db), _=Depends(require_admin)):
    return quality.latest_report(db)


@router.get("/sources")
def sources(db: Session = Depends(get_db), _=Depends(require_admin)):
    from app.models import IngestedRecord

    out = []
    for s in SOURCES.values():
        n, last = db.execute(select(func.count(), func.max(IngestedRecord.last_seen_at)).where(IngestedRecord.source == s.name)).one()
        out.append({"name": s.name, "contract_version": s.version, "origin": s.origin, "owner": s.owner, "mode": s.mode,
                    "freshness_hours": s.freshness_hours, "records": n, "last_seen_at": last.isoformat() if last else None,
                    "contract": s.contract.model_json_schema()})
    return {"sources": out}


class IngestIn(BaseModel):
    records: list[dict] = Field(min_length=1, max_length=ingestion.MAX_BATCH)


@router.post("/ingest/{source}")
def ingest(source: str, body: IngestIn, db: Session = Depends(get_db), admin=Depends(require_admin)):
    if source not in SOURCES:
        raise not_found("Source")
    stats = ingestion.ingest(db, source, body.records)
    audit(db, admin.id, "ingest.batch", source, **{k: v for k, v in stats.items() if isinstance(v, int)})
    db.commit()
    return stats


@router.get("/quarantine")
def quarantine(
    source: str | None = None,
    status: Literal["open", "reprocessed", "discarded"] = "open",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    from app.models import QuarantinedRecord as Q

    q = select(Q).where(Q.status == status)
    if source:
        q = q.where(Q.source == source)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(Q.created_at.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "items": [{"id": str(r.id), "source": r.source, "natural_key": r.natural_key, "reason": r.reason,
                                       "errors": r.errors, "raw": r.raw, "created_at": r.created_at.isoformat()} for r in rows]}


@router.post("/quarantine/{record_id}/discard")
def discard(record_id: uuid.UUID, db: Session = Depends(get_db), admin=Depends(require_admin)):
    from app.models import QuarantinedRecord

    r = db.get(QuarantinedRecord, record_id)
    if r is None or r.status != "open":
        raise not_found("Open quarantined record")
    r.status, r.resolved_at = "discarded", datetime.now(UTC)
    audit(db, admin.id, "quarantine.discard", str(record_id), source=r.source)
    db.commit()
    return {"status": "discarded"}


@router.get("/schema-changes")
def schema_changes(status: Literal["pending", "accepted", "rejected"] = "pending", db: Session = Depends(get_db), _=Depends(require_admin)):
    from app.models import SchemaObservation as S

    rows = db.scalars(select(S).where(S.status == status).order_by(S.first_seen_at.desc())).all()
    return {"items": [{"id": str(r.id), "source": r.source, "field": r.field, "change": r.change, "breaking": r.breaking,
                       "sample": r.sample, "seen_count": r.seen_count, "first_seen_at": r.first_seen_at.isoformat()} for r in rows]}


class DecisionIn(BaseModel):
    decision: Literal["accept", "reject"]
    note: str = Field(default="", max_length=300)


@router.post("/schema-changes/{obs_id}/decision")
def decide_schema_change(obs_id: uuid.UUID, body: DecisionIn, db: Session = Depends(get_db), admin=Depends(require_admin)):
    """Accepting an added field means: stop flagging it (it is still dropped, not stored). Breaking
    changes cannot be accepted here: they need a contract change in code and a reviewed migration."""
    from app.models import SchemaObservation

    obs = db.get(SchemaObservation, obs_id)
    if obs is None:
        raise not_found("Schema change")
    if body.decision == "accept" and obs.breaking:
        raise AppError(409, "breaking_change", "Breaking changes need a contract update and a reviewed migration; they can only be rejected here.")
    obs.status = "accepted" if body.decision == "accept" else "rejected"
    obs.decided_at, obs.decided_by = datetime.now(UTC), admin.id
    audit(db, admin.id, f"schema_change.{obs.status}", f"{obs.source}.{obs.field}", change=obs.change, note=body.note)
    db.commit()
    return {"status": obs.status}


@router.get("/approvals")
def approvals(status: Literal["pending", "approved", "rejected"] = "pending", db: Session = Depends(get_db), _=Depends(require_admin)):
    from app.models import ApprovalRequest as A

    rows = db.scalars(select(A).where(A.status == status).order_by(A.created_at.desc()).limit(100)).all()
    return {"items": [{"id": str(r.id), "kind": r.kind, "title": r.title, "payload": r.payload, "requested_by": r.requested_by,
                       "created_at": r.created_at.isoformat(), "note": r.note} for r in rows]}


class ApprovalDecisionIn(BaseModel):
    approve: bool
    note: str = Field(default="", max_length=300)


@router.post("/approvals/{request_id}/decision")
def decide_approval(request_id: uuid.UUID, body: ApprovalDecisionIn, db: Session = Depends(get_db), admin=Depends(require_admin)):
    out = decide(db, request_id, body.approve, admin, body.note)
    db.commit()
    return out


@router.get("/notifications")
def admin_notifications(limit: int = Query(30, ge=1, le=100), db: Session = Depends(get_db), _=Depends(require_admin)):
    from app.models import Notification as N

    rows = db.scalars(select(N).where(N.audience == "admin").order_by(N.created_at.desc()).limit(limit)).all()
    return {"items": [{"id": str(r.id), "kind": r.kind, "title": r.title, "body": r.body, "created_at": r.created_at.isoformat()} for r in rows]}


# ------------------------------------------------------------------ students: their own notifications

student = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


@student.get("")
def my_notifications(unread_only: bool = False, limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db),
                     user=Depends(current_user)):
    from app.models import Notification as N

    q = select(N).where(N.user_id == user.id, N.audience == "student")
    if unread_only:
        q = q.where(N.read_at.is_(None))
    rows = db.scalars(q.order_by(N.created_at.desc()).limit(limit)).all()
    unread = db.scalar(select(func.count()).where(N.user_id == user.id, N.read_at.is_(None)))
    return {"unread": unread, "items": [{"id": str(r.id), "kind": r.kind, "title": r.title, "body": r.body,
                                         "created_at": r.created_at.isoformat(), "read": r.read_at is not None} for r in rows]}


@student.post("/{nid}/read")
def mark_read(nid: uuid.UUID, db: Session = Depends(get_db),
              user=Depends(current_user)):
    from app.models import Notification

    n = db.get(Notification, nid)
    if n is None or n.user_id != user.id:
        raise not_found("Notification")
    n.read_at = n.read_at or datetime.now(UTC)
    db.commit()
    return {"read": True}
