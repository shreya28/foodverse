"""Event handlers: incremental, event-driven updates to the feature layer and student alerts.

The scheduled pipelines rebuild the same tables in full, so a missed or failed event is corrected
on the next rebuild (handlers are an optimisation for freshness, not the only source of truth).
"""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.events import EventType, emit, handles

# Event type -> interaction counter it increments.
COUNTERS = {
    EventType.FOOD_VIEWED: "views",
    EventType.FOOD_SAVED: "saves",
    EventType.RECOMMENDATION_SHOWN: "shown",
    EventType.RECOMMENDATION_CLICKED: "clicks",
    EventType.RECOMMENDATION_SELECTED: "selects",
    EventType.RECOMMENDATION_DISMISSED: "dismisses",
}


def bump(db: Session, user_id: uuid.UUID, item_id: uuid.UUID, column: str, by: int = 1, at=None) -> None:
    from app.models import UserItemInteraction as UI

    values = {"user_id": user_id, "food_item_id": item_id, column: by}
    if at is not None:
        values["last_at"] = at
    stmt = insert(UI).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=["user_id", "food_item_id"],
        set_={column: getattr(UI, column) + by, "last_at": func.greatest(UI.last_at, stmt.excluded.last_at)},
    )
    db.execute(stmt)


@handles(*COUNTERS)
def count_interaction(db: Session, ev) -> None:
    if ev.user_id is None:
        return
    bump(db, ev.user_id, uuid.UUID(ev.payload["food_item_id"]), COUNTERS[EventType(ev.type)], at=ev.occurred_at)


@handles(EventType.FOOD_UNSAVED)
def unsave(db: Session, ev) -> None:
    if ev.user_id is not None:
        bump(db, ev.user_id, uuid.UUID(ev.payload["food_item_id"]), "saves", by=-1, at=ev.occurred_at)


@handles(EventType.RECOMMENDATION_RATED)
def rated(db: Session, ev) -> None:
    vote = ev.payload["vote"]
    if ev.user_id is not None and vote in ("up", "down"):
        bump(db, ev.user_id, uuid.UUID(ev.payload["food_item_id"]), f"rated_{vote}", at=ev.occurred_at)


@handles(EventType.EXPENSE_RECORDED)
def expense(db: Session, ev) -> None:
    from app.models import Expense

    exp = db.get(Expense, uuid.UUID(ev.payload["expense_id"]))
    if exp is None or ev.user_id is None:
        return  # deleted since: the nightly rebuild has the final word
    if exp.food_item_id:
        bump(db, ev.user_id, exp.food_item_id, "purchases", at=ev.occurred_at)
    check_budget_thresholds(db, ev.user_id, date.fromisoformat(ev.payload["spent_on"]))


def check_budget_thresholds(db: Session, user_id: uuid.UUID, day: date) -> list[str]:
    """Emit BUDGET_THRESHOLD_REACHED once per period and threshold (alert %, then 100%)."""
    from app.models import Budget, Expense

    month = day.replace(day=1)
    budget = db.scalar(select(Budget).where(Budget.user_id == user_id, Budget.month == month))
    if budget is None:
        return []
    local_day = func.date(func.timezone(get_settings().timezone, Expense.spent_at))
    spent_month = db.scalar(select(func.coalesce(func.sum(Expense.amount), 0)).where(
        Expense.user_id == user_id, local_day >= month, local_day <= day)) or Decimal(0)
    spent_day = db.scalar(select(func.coalesce(func.sum(Expense.amount), 0)).where(
        Expense.user_id == user_id, local_day == day)) or Decimal(0)
    fired = []
    checks = [("monthly", float(spent_month), float(budget.monthly_limit), month.isoformat())]
    if budget.daily_target:
        checks.append(("daily", float(spent_day), float(budget.daily_target), day.isoformat()))
    for period, spent, limit, period_key in checks:
        for threshold in sorted({budget.alert_threshold_pct / 100, 1.0}):
            if spent >= limit * threshold:
                new = emit(db, EventType.BUDGET_THRESHOLD_REACHED,
                           {"period": period, "threshold": threshold, "spent": round(spent, 2), "limit": round(limit, 2)},
                           user_id=user_id, entity_type="budget", entity_id=budget.id,
                           dedupe_key=f"budget:{user_id}:{period}:{period_key}:{threshold}")
                if new:
                    fired.append(f"{period}:{threshold}")
    return fired


@handles(EventType.BUDGET_THRESHOLD_REACHED)
def budget_alert(db: Session, ev) -> None:
    from app.models import Notification

    p = ev.payload
    over = p["threshold"] >= 1.0
    what = "today's food target" if p["period"] == "daily" else "this month's food budget"
    title = f"You've used all of {what}" if over else f"You've used {round(p['threshold'] * 100)}% of {what}"
    body = f"Spent ₹{p['spent']:,.0f} of ₹{p['limit']:,.0f}. Last Call deals and lighter meals can help you stay on track."
    db.execute(insert(Notification).values(
        user_id=ev.user_id, audience="student", kind="budget_threshold", title=title, body=body, dedupe_key=f"evt:{ev.id}",
    ).on_conflict_do_nothing(index_elements=["dedupe_key"]))


@handles(EventType.SURPLUS_LISTING_EXPIRING)
def expiring_saved_deal(db: Session, ev) -> None:
    """Tell students who saved this dish that a discounted Last Call portion is about to close."""
    from app.models import Notification, SavedFoodItem, SurplusListing

    listing = db.get(SurplusListing, uuid.UUID(ev.payload["listing_id"]))
    if listing is None or listing.food_item_id is None:
        return
    savers = db.scalars(select(SavedFoodItem.user_id).where(SavedFoodItem.food_item_id == listing.food_item_id)).all()
    for uid in savers:
        db.execute(insert(Notification).values(
            user_id=uid, audience="student", kind="last_call_expiring",
            title=f"Last Call: {listing.title} closes soon",
            body=f"A dish you saved is ₹{listing.discounted_price:,.0f} on Last Call for about {ev.payload.get('minutes_left') or 30} more minutes (demo data).",
            dedupe_key=f"expiring:{listing.id}:{uid}",
        ).on_conflict_do_nothing(index_elements=["dedupe_key"]))
