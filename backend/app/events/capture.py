"""Change-data capture: turn committed changes to operational rows into domain events.

One `before_flush` hook covers every code path that saves food, records an expense, shows or rates a
recommendation, reserves Last Call food or books an experience, so no endpoint can forget to emit.
Events join the same transaction as the change: if it rolls back, the event never existed.
"""

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.events.bus import emit
from app.events.schemas import EventType

_installed = False


def _ensure_id(obj) -> uuid.UUID:
    if obj.id is None:
        obj.id = uuid.uuid4()
    return obj.id


def _status_became(obj, value: str) -> bool:
    hist = inspect(obj).attrs.status.history
    return bool(hist.added) and hist.added[0] == value and (not hist.deleted or hist.deleted[0] != value)


def _local_date(ts: datetime | None) -> str:
    tz = ZoneInfo(get_settings().timezone)
    ts = ts or datetime.now(tz)
    return (ts.astimezone(tz) if ts.tzinfo else ts).date().isoformat()


def _capture(session: Session, _ctx, _instances) -> None:
    from app.models import (
        Event,
        Expense,
        ExperienceBooking,
        Recommendation,
        RecommendationFeedback,
        SavedFoodItem,
        SurplusListing,
        SurplusReservation,
    )

    if session.info.get("capture_disabled"):
        return
    for obj in list(session.new):
        if isinstance(obj, Event):
            continue
        if isinstance(obj, Expense):
            eid = _ensure_id(obj)
            emit(session, EventType.EXPENSE_RECORDED,
                 {"expense_id": eid, "amount": float(obj.amount), "category": obj.category, "spent_on": _local_date(obj.spent_at)},
                 user_id=obj.user_id, entity_type="expense", entity_id=eid)
        elif isinstance(obj, SavedFoodItem):
            emit(session, EventType.FOOD_SAVED, {"food_item_id": obj.food_item_id, "source": "saved"},
                 user_id=obj.user_id, entity_type="food_item", entity_id=obj.food_item_id)
        elif isinstance(obj, Recommendation):
            rid = _ensure_id(obj)
            emit(session, EventType.RECOMMENDATION_SHOWN,
                 {"recommendation_id": rid, "food_item_id": obj.food_item_id, "rank": obj.rank or 1, "score": float(obj.score),
                  "source": obj.source, "model_version": (obj.breakdown or {}).get("model_version", "rules-v1")},
                 user_id=obj.user_id, entity_type="recommendation", entity_id=rid)
        elif isinstance(obj, RecommendationFeedback):
            rec = obj.recommendation or session.get(Recommendation, obj.recommendation_id)
            if rec is None:
                continue
            emit(session, EventType.RECOMMENDATION_RATED,
                 {"recommendation_id": rec.id, "food_item_id": rec.food_item_id, "vote": obj.vote},
                 user_id=obj.user_id, entity_type="recommendation", entity_id=rec.id)
            if obj.vote == "chosen":
                emit(session, EventType.RECOMMENDATION_SELECTED,
                     {"recommendation_id": rec.id, "food_item_id": rec.food_item_id, "rank": rec.rank or 1, "score": float(rec.score),
                      "source": rec.source, "model_version": (rec.breakdown or {}).get("model_version", "rules-v1")},
                     user_id=obj.user_id, entity_type="recommendation", entity_id=rec.id,
                     dedupe_key=f"selected:{rec.id}")
        elif isinstance(obj, SurplusListing):
            lid = _ensure_id(obj)
            emit(session, EventType.SURPLUS_LISTING_CREATED,
                 {"listing_id": lid, "quantity": obj.quantity_total, "price": float(obj.discounted_price)},
                 entity_type="surplus_listing", entity_id=lid)
        elif isinstance(obj, SurplusReservation) and (obj.status or "reserved") == "reserved":
            rid = _ensure_id(obj)
            emit(session, EventType.SURPLUS_RESERVED, {"listing_id": obj.listing_id, "quantity": obj.quantity, "price": float(obj.unit_price)},
                 user_id=obj.user_id, entity_type="surplus_reservation", entity_id=rid, dedupe_key=f"reserved:{rid}")
        elif isinstance(obj, ExperienceBooking) and (obj.status or "confirmed") == "confirmed":
            bid = _ensure_id(obj)
            emit(session, EventType.EXPERIENCE_BOOKED, {"booking_id": bid, "experience_id": obj.experience_id, "group_size": obj.group_size},
                 user_id=obj.user_id, entity_type="experience_booking", entity_id=bid, dedupe_key=f"booked:{bid}")
    for obj in list(session.dirty):
        # Paid checkouts: a pending_payment reservation or booking that becomes reserved / confirmed.
        if isinstance(obj, SurplusReservation) and _status_became(obj, "reserved"):
            emit(session, EventType.SURPLUS_RESERVED, {"listing_id": obj.listing_id, "quantity": obj.quantity, "price": float(obj.unit_price)},
                 user_id=obj.user_id, entity_type="surplus_reservation", entity_id=obj.id, dedupe_key=f"reserved:{obj.id}")
        elif isinstance(obj, ExperienceBooking) and _status_became(obj, "confirmed"):
            emit(session, EventType.EXPERIENCE_BOOKED, {"booking_id": obj.id, "experience_id": obj.experience_id, "group_size": obj.group_size},
                 user_id=obj.user_id, entity_type="experience_booking", entity_id=obj.id, dedupe_key=f"booked:{obj.id}")
    for obj in list(session.deleted):
        if isinstance(obj, SavedFoodItem):
            emit(session, EventType.FOOD_UNSAVED, {"food_item_id": obj.food_item_id, "source": "saved"},
                 user_id=obj.user_id, entity_type="food_item", entity_id=obj.food_item_id)


def install() -> None:
    global _installed
    if not _installed:
        event.listen(Session, "before_flush", _capture)
        _installed = True
