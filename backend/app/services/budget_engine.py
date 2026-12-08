"""Swiggy Pocket calculations. Every figure is computed from persisted Expense rows."""

import calendar
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Budget, Expense
from app.services.availability_engine import resolve_now, tz

CATEGORIES = ("meals", "snacks", "beverages", "late_night", "groceries", "dining_out", "last_call", "experiences")


def money(v: Decimal | float | int | None) -> float:
    return float(Decimal(v or 0).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def month_start(d: date) -> date:
    return d.replace(day=1)


def _bounds(start: date, end_exclusive: date) -> tuple[datetime, datetime]:
    z = tz()
    return (
        datetime(start.year, start.month, start.day, tzinfo=z),
        datetime(end_exclusive.year, end_exclusive.month, end_exclusive.day, tzinfo=z),
    )


def spent_between(db: Session, user_id: uuid.UUID, start: date, end_exclusive: date) -> Decimal:
    lo, hi = _bounds(start, end_exclusive)
    total = db.scalar(
        select(func.coalesce(func.sum(Expense.amount), 0)).where(
            Expense.user_id == user_id, Expense.spent_at >= lo, Expense.spent_at < hi
        )
    )
    return Decimal(total or 0)


def get_budget(db: Session, user_id: uuid.UUID, month: date) -> Budget | None:
    return db.scalar(select(Budget).where(Budget.user_id == user_id, Budget.month == month_start(month)))


@dataclass
class PocketSnapshot:
    month: date
    has_budget: bool
    monthly_limit: float
    weekly_limit: float | None
    daily_target: float | None
    spent_month: float
    spent_week: float
    spent_today: float
    remaining_month: float
    remaining_week: float | None
    remaining_today: float | None
    days_left: int
    daily_average: float
    safe_daily_spend: float | None
    used_pct: float
    alert_threshold_pct: int
    alerts: list[dict]


def snapshot(db: Session, user_id: uuid.UUID, at: datetime | None = None) -> PocketSnapshot:
    now = at or resolve_now()
    today = now.date()
    m_start = month_start(today)
    days_in_month = calendar.monthrange(today.year, today.month)[1]
    m_end = m_start + timedelta(days=days_in_month)
    w_start = today - timedelta(days=today.weekday())

    budget = get_budget(db, user_id, today)
    spent_month = spent_between(db, user_id, m_start, m_end)
    spent_week = spent_between(db, user_id, w_start, w_start + timedelta(days=7))
    spent_today = spent_between(db, user_id, today, today + timedelta(days=1))

    limit = Decimal(budget.monthly_limit) if budget else Decimal(0)
    weekly = Decimal(budget.weekly_limit) if budget and budget.weekly_limit else None
    daily = Decimal(budget.daily_target) if budget and budget.daily_target else None
    days_elapsed = today.day
    days_left = days_in_month - today.day + 1  # including today
    remaining = limit - spent_month
    safe_daily = (remaining + spent_today) / days_left if budget and days_left > 0 else None
    used_pct = float(spent_month / limit * 100) if limit > 0 else 0.0
    threshold = budget.alert_threshold_pct if budget else 80

    alerts: list[dict] = []
    if budget:
        if remaining < 0:
            alerts.append({"level": "danger", "title": "Monthly budget exceeded", "message": f"You are ₹{money(-remaining):,.0f} over this month's food budget."})
        elif used_pct >= threshold:
            alerts.append({"level": "warning", "title": f"{used_pct:.0f}% of budget used", "message": f"₹{money(remaining):,.0f} left for the remaining {days_left} days."})
        if weekly is not None and spent_week > weekly:
            alerts.append({"level": "warning", "title": "Over this week's limit", "message": f"Spent ₹{money(spent_week):,.0f} of ₹{money(weekly):,.0f} this week."})
        if daily is not None and spent_today > daily:
            alerts.append({"level": "info", "title": "Today's target crossed", "message": f"₹{money(spent_today):,.0f} spent today against a ₹{money(daily):,.0f} target."})

    return PocketSnapshot(
        month=m_start,
        has_budget=budget is not None,
        monthly_limit=money(limit),
        weekly_limit=money(weekly) if weekly is not None else None,
        daily_target=money(daily) if daily is not None else None,
        spent_month=money(spent_month),
        spent_week=money(spent_week),
        spent_today=money(spent_today),
        remaining_month=money(remaining),
        remaining_week=money(weekly - spent_week) if weekly is not None else None,
        remaining_today=money(daily - spent_today) if daily is not None else None,
        days_left=days_left,
        daily_average=money(spent_month / days_elapsed) if days_elapsed else 0.0,
        safe_daily_spend=money(safe_daily) if safe_daily is not None else None,
        used_pct=round(used_pct, 1),
        alert_threshold_pct=threshold,
        alerts=alerts,
    )


def meal_cap(snap: PocketSnapshot) -> float | None:
    """A sensible per-meal ceiling derived from what is left today (or the safe daily spend)."""
    if not snap.has_budget:
        return None
    if snap.remaining_today is not None:
        return max(snap.remaining_today, 0.0)
    if snap.safe_daily_spend is not None:
        return max(snap.safe_daily_spend - snap.spent_today, 0.0)
    return None


def daily_series(db: Session, user_id: uuid.UUID, at: datetime | None = None) -> list[dict]:
    now = at or resolve_now()
    today = now.date()
    m_start = month_start(today)
    lo, hi = _bounds(m_start, today + timedelta(days=1))
    day = func.date(func.timezone(str(tz()), Expense.spent_at))
    rows = db.execute(
        select(day.label("d"), func.sum(Expense.amount))
        .where(Expense.user_id == user_id, Expense.spent_at >= lo, Expense.spent_at < hi)
        .group_by("d")
    ).all()
    by_day = {r[0]: Decimal(r[1]) for r in rows}
    out, running = [], Decimal(0)
    d = m_start
    while d <= today:
        amt = by_day.get(d, Decimal(0))
        running += amt
        out.append({"date": d.isoformat(), "amount": money(amt), "cumulative": money(running)})
        d += timedelta(days=1)
    return out


def category_breakdown(db: Session, user_id: uuid.UUID, at: datetime | None = None) -> list[dict]:
    now = at or resolve_now()
    m_start = month_start(now.date())
    days = calendar.monthrange(now.year, now.month)[1]
    lo, hi = _bounds(m_start, m_start + timedelta(days=days))
    rows = db.execute(
        select(Expense.category, func.sum(Expense.amount), func.count())
        .where(Expense.user_id == user_id, Expense.spent_at >= lo, Expense.spent_at < hi)
        .group_by(Expense.category)
        .order_by(func.sum(Expense.amount).desc())
    ).all()
    return [{"category": c, "amount": money(a), "count": n} for c, a, n in rows]


def monthly_history(db: Session, user_id: uuid.UUID, months: int = 6, at: datetime | None = None) -> list[dict]:
    now = at or resolve_now()
    out = []
    y, m = now.year, now.month
    for _ in range(months):
        start = date(y, m, 1)
        end = start + timedelta(days=calendar.monthrange(y, m)[1])
        b = get_budget(db, user_id, start)
        out.append({
            "month": start.isoformat(),
            "spent": money(spent_between(db, user_id, start, end)),
            "budget": money(b.monthly_limit) if b else None,
        })
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(out))
