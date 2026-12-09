"""Human-in-the-loop approvals.

The system files an ApprovalRequest for actions it must not take alone (model promotion, schema
changes, data deletion). Only an administrator's approval runs the registered executor, inside the
same transaction as the decision and its audit record.
"""

from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.admin import audit
from app.core.errors import AppError, not_found

Executor = Callable[[Session, dict], dict]
EXECUTORS: dict[str, Executor] = {}


def executor(kind: str):
    def deco(fn: Executor) -> Executor:
        EXECUTORS[kind] = fn
        return fn

    return deco


def request_approval(db: Session, kind: str, title: str, payload: dict, requested_by: str) -> bool:
    """File a request unless an identical one is already pending. Returns True if a new one was filed."""
    from app.models import ApprovalRequest

    pending = db.scalars(select(ApprovalRequest).where(ApprovalRequest.kind == kind, ApprovalRequest.status == "pending")).all()
    if any(p.payload == payload for p in pending):
        return False
    db.add(ApprovalRequest(kind=kind, title=title[:200], payload=payload, requested_by=requested_by))
    db.flush()
    return True


def decide(db: Session, request_id, approve: bool, admin, note: str = "") -> dict:
    from app.models import ApprovalRequest

    req = db.get(ApprovalRequest, request_id, with_for_update=True)
    if req is None:
        raise not_found("Approval request")
    if req.status != "pending":
        raise AppError(409, "already_decided", f"This request was already {req.status}.")
    result: dict = {}
    if approve:
        fn = EXECUTORS.get(req.kind)
        if fn is None:
            raise AppError(409, "no_executor", "There is no automated action for this kind of request; carry it out manually.")
        result = fn(db, req.payload)
    req.status = "approved" if approve else "rejected"
    req.decided_at, req.decided_by, req.note = datetime.now(UTC), admin.id, note[:300]
    audit(db, admin.id, f"approval.{req.status}", str(req.id), kind=req.kind, title=req.title, result=result)
    return {"id": str(req.id), "status": req.status, "result": result}
