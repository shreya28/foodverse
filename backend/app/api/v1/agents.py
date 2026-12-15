"""Agents API: run the orchestrator, read your own tasks and traces, confirm or decline proposals."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.orchestrator import run_task, task_payload
from app.agents.specialists import AGENTS
from app.core.database import get_db
from app.core.errors import AppError, not_found
from app.core.security import RateLimiter, client_key, current_user
from app.models.agents import AgentAction, AgentTask
from app.services.availability_engine import resolve_now

router = APIRouter(prefix="/api/v1/agents", tags=["agents"])
orchestrate_limiter = RateLimiter(limit=20, window_seconds=60)


class OrchestrateIn(BaseModel):
    message: str = Field(min_length=3, max_length=500)
    at: str | None = Field(None, description="Demo clock override (ISO time), as elsewhere in the app")


@router.get("")
def registry(_=Depends(current_user)):
    """The agents, what each may do, and their time limits."""
    return {"agents": [a.describe() for a in AGENTS.values()],
            "never": ["read or change another student's data", "run SQL or system commands", "change infrastructure",
                      "purchase, book, reserve or change your money without your confirmation",
                      "create Swiggy carts, place Swiggy orders, book tables or use your saved Swiggy addresses"]}


@router.post("/orchestrate", status_code=201)
def orchestrate(body: OrchestrateIn, request: Request, db: Session = Depends(get_db), user=Depends(current_user)):
    orchestrate_limiter.check(f"agents:{user.id}")
    task = run_task(db, user, body.message.strip(), resolve_now(body.at), ai_key=client_key(request))
    db.commit()
    return task_payload(task)


def _own_task(db: Session, user, task_id: uuid.UUID) -> AgentTask:
    t = db.get(AgentTask, task_id)
    if t is None or t.user_id != user.id:
        raise not_found("Task")
    return t


@router.get("/tasks/{task_id}")
def get_task(task_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(current_user)):
    task = _own_task(db, user, task_id)
    out = task_payload(task)
    actions = db.scalars(select(AgentAction).where(AgentAction.task_id == task.id)).all()
    out["actions"] = [{"id": str(a.id), "kind": a.kind, "summary": a.summary, "status": _status(a), "result": a.result} for a in actions]
    return out


@router.get("/tasks")
def list_tasks(page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=50), db: Session = Depends(get_db), user=Depends(current_user)):
    q = select(AgentTask).where(AgentTask.user_id == user.id)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(AgentTask.created_at.desc()).offset((page - 1) * size).limit(size))
    return {"items": [{"id": str(t.id), "message": t.message, "status": t.status, "created_at": t.created_at.isoformat(),
                       "summary": (t.result or {}).get("summary")} for t in rows], "page": page, "size": size, "total": total}


def _status(a: AgentAction) -> str:
    return "expired" if a.status == "proposed" and a.expires_at < datetime.now(UTC) else a.status


def _own_action(db: Session, user, action_id: uuid.UUID) -> AgentAction:
    a = db.scalar(select(AgentAction).where(AgentAction.id == action_id).with_for_update())
    if a is None or a.user_id != user.id:
        raise not_found("Action")
    st = _status(a)
    if st != "proposed":
        raise AppError(409, "action_closed", f"This action is already {st}.")
    return a


@router.post("/actions/{action_id}/confirm")
def confirm(action_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(current_user)):
    """The student's explicit confirmation is the only way a proposed action runs."""
    from app.models import Expense, FoodItem
    from app.services import budget_engine

    a = _own_action(db, user, action_id)
    if a.kind != "log_expense":  # the database also restricts kinds
        raise AppError(422, "unsupported_action", "Unsupported action.")
    item = None
    if a.payload.get("food_item_id"):
        item = db.get(FoodItem, uuid.UUID(a.payload["food_item_id"]))
        if item is None:
            raise AppError(409, "stale_action", "That dish is no longer in the catalogue.")
        note = f"{item.name} (via Crave AI agents)"
    else:  # a live Swiggy dish: no catalogue row, so keep its name and restaurant in the note
        note = f"{a.payload['name']} from {a.payload.get('restaurant', 'Swiggy')} (live Swiggy, via Crave AI agents)"[:200]
    now = resolve_now()
    exp = Expense(user_id=user.id, amount=Decimal(str(a.payload["amount"])), category=a.payload["category"],
                  note=note, spent_at=now, source="crave_ai", food_item_id=item.id if item else None)
    db.add(exp)
    db.flush()
    a.status, a.decided_at = "confirmed", datetime.now(UTC)
    a.result = {"expense_id": str(exp.id), "amount": float(exp.amount)}
    db.commit()
    snap = budget_engine.snapshot(db, user.id, now)
    return {"status": "confirmed", **a.result, "pocket": {"spent_today": snap.spent_today, "remaining_month": snap.remaining_month}}


@router.post("/actions/{action_id}/decline")
def decline(action_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(current_user)):
    a = _own_action(db, user, action_id)
    a.status, a.decided_at = "declined", datetime.now(UTC)
    db.commit()
    return {"status": "declined"}
