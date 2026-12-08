"""Swiggy Pocket: budgets and expenses. Totals are always computed from Expense rows."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import not_found
from app.core.security import current_user
from app.models import Budget, Expense, User
from app.services import budget_engine
from app.services.availability_engine import resolve_now, tz
from app.services.intent import CraveIntent
from app.services.recommendation import rank

router = APIRouter(prefix="/api/pocket", tags=["pocket"])

Category = Literal["meals", "snacks", "beverages", "late_night", "groceries", "dining_out", "last_call", "experiences"]


class BudgetIn(BaseModel):
    monthly_limit: Decimal = Field(gt=0, le=200000, decimal_places=2)
    weekly_limit: Decimal | None = Field(default=None, gt=0, le=100000, decimal_places=2)
    daily_target: Decimal | None = Field(default=None, gt=0, le=20000, decimal_places=2)
    alert_threshold_pct: int = Field(default=80, ge=50, le=100)
    month: date | None = None

    @model_validator(mode="after")
    def _consistent(self):
        if self.weekly_limit and self.weekly_limit > self.monthly_limit:
            raise ValueError("The weekly limit cannot be more than the monthly budget.")
        if self.daily_target and self.daily_target > self.monthly_limit:
            raise ValueError("The daily target cannot be more than the monthly budget.")
        return self


class ExpenseIn(BaseModel):
    amount: Decimal = Field(gt=0, le=50000, decimal_places=2)
    category: Category
    note: str = Field(default="", max_length=200)
    spent_at: datetime | None = None


class ExpensePatch(BaseModel):
    amount: Decimal | None = Field(default=None, gt=0, le=50000, decimal_places=2)
    category: Category | None = None
    note: str | None = Field(default=None, max_length=200)
    spent_at: datetime | None = None


def expense_payload(e: Expense) -> dict:
    return {
        "id": str(e.id), "amount": budget_engine.money(e.amount), "category": e.category, "note": e.note,
        "spent_at": e.spent_at.astimezone(tz()).isoformat(), "source": e.source,
        "food_item_id": str(e.food_item_id) if e.food_item_id else None,
    }


def _owned(db: Session, user: User, eid: uuid.UUID) -> Expense:
    e = db.scalar(select(Expense).where(Expense.id == eid, Expense.user_id == user.id))
    if e is None:
        raise not_found("Expense")
    return e


@router.get("/summary")
def summary(at: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    now = resolve_now(at)
    snap = budget_engine.snapshot(db, user.id, now)
    recent = list(db.scalars(select(Expense).where(Expense.user_id == user.id).order_by(Expense.spent_at.desc()).limit(6)))
    return {
        "snapshot": snap.__dict__ | {"month": snap.month.isoformat()},
        "daily": budget_engine.daily_series(db, user.id, now),
        "categories": budget_engine.category_breakdown(db, user.id, now),
        "history": budget_engine.monthly_history(db, user.id, 6, now),
        "recent": [expense_payload(e) for e in recent],
    }


@router.put("/budget")
def set_budget(body: BudgetIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    month = budget_engine.month_start(body.month or resolve_now().date())
    b = budget_engine.get_budget(db, user.id, month)
    if b is None:
        b = Budget(user_id=user.id, month=month, monthly_limit=body.monthly_limit)
        db.add(b)
    b.monthly_limit = body.monthly_limit
    b.weekly_limit = body.weekly_limit
    b.daily_target = body.daily_target
    b.alert_threshold_pct = body.alert_threshold_pct
    db.commit()
    return {"budget": {"month": month.isoformat(), "monthly_limit": float(b.monthly_limit), "weekly_limit": float(b.weekly_limit) if b.weekly_limit else None, "daily_target": float(b.daily_target) if b.daily_target else None, "alert_threshold_pct": b.alert_threshold_pct}}


@router.get("/expenses")
def list_expenses(
    category: Category | None = None,
    q: str | None = Query(default=None, max_length=60),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    base = select(Expense).where(Expense.user_id == user.id)
    if category:
        base = base.where(Expense.category == category)
    if q:
        base = base.where(Expense.note.ilike(f"%{q.replace('%', '').replace('_', '')}%"))
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(base.order_by(Expense.spent_at.desc()).offset((page - 1) * page_size).limit(page_size))
    return {"expenses": [expense_payload(e) for e in rows], "total": total, "page": page, "page_size": page_size}


@router.post("/expenses", status_code=201)
def add_expense(body: ExpenseIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    spent = body.spent_at or resolve_now()
    if spent.tzinfo is None:
        spent = spent.replace(tzinfo=tz())
    e = Expense(user_id=user.id, amount=body.amount, category=body.category, note=body.note.strip(), spent_at=spent, source="manual")
    db.add(e)
    db.commit()
    return {"expense": expense_payload(e)}


@router.patch("/expenses/{eid}")
def update_expense(eid: uuid.UUID, body: ExpensePatch, db: Session = Depends(get_db), user: User = Depends(current_user)):
    e = _owned(db, user, eid)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is None:
            continue
        if k == "spent_at" and v.tzinfo is None:
            v = v.replace(tzinfo=tz())
        if k == "note":
            v = v.strip()
        setattr(e, k, v)
    db.commit()
    return {"expense": expense_payload(e)}


@router.delete("/expenses/{eid}", status_code=204)
def delete_expense(eid: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    e = _owned(db, user, eid)
    db.delete(e)
    db.commit()


@router.get("/affordable")
def affordable(at: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Meals that fit what is left today (or a safe daily spend when no daily target is set)."""
    now = resolve_now(at)
    snap = budget_engine.snapshot(db, user.id, now)
    cap = budget_engine.meal_cap(snap)
    intent = CraveIntent(max_price=int(cap) if cap and cap >= 40 else None)
    result = rank(db, user, intent, now, limit=6)
    return {"cap": cap, "items": result.items}
