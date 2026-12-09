"""PostgreSQL-backed event bus.

`emit()` validates the payload against its contract and adds the event to the caller's transaction,
so an event exists only if the change that caused it was committed. `process_pending()` runs the
registered handlers later (from the job runner), with per-event savepoints, retries and quarantine.
Kafka or similar would only be worth it at a scale this prototype does not have.
"""

import logging
import uuid
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime

from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.events.schemas import PAYLOADS, EventType

log = logging.getLogger("foodverse.events")

MAX_ATTEMPTS = 5
Handler = Callable[[Session, "object"], None]
_handlers: dict[EventType, list[Handler]] = defaultdict(list)


def handles(*types: EventType):
    """Register a handler for one or more event types."""

    def deco(fn: Handler) -> Handler:
        for t in types:
            _handlers[t].append(fn)
        return fn

    return deco


def handlers_for(t: str) -> list[Handler]:
    return list(_handlers.get(EventType(t), []))


def emit(
    db: Session,
    type_: EventType,
    payload: dict,
    *,
    user_id: uuid.UUID | None = None,
    entity_type: str = "",
    entity_id: str | uuid.UUID = "",
    dedupe_key: str | None = None,
) -> bool:
    """Queue an event in the current transaction. Returns False if it was a duplicate."""
    from app.models import Event

    version, schema = PAYLOADS[type_]
    try:
        clean = schema.model_validate(payload).model_dump(mode="json")
    except ValidationError as exc:
        raise AppError(422, "invalid_event", f"{type_} payload does not match its contract.", exc.error_count()) from None
    values = dict(
        id=uuid.uuid4(), type=type_.value, schema_version=version, user_id=user_id,
        entity_type=entity_type, entity_id=str(entity_id), payload=clean, dedupe_key=dedupe_key,
        status="pending", attempts=0, last_error="",
    )
    if dedupe_key is None:
        db.add(Event(**values))
        return True
    stmt = insert(Event).values(**values).on_conflict_do_nothing(index_elements=["dedupe_key"]).returning(Event.id)
    return db.execute(stmt).scalar() is not None


def process_pending(db: Session, limit: int = 500, rounds: int = 3) -> dict:
    """Run handlers for pending (and retryable failed) events. Handlers may emit follow-up events
    (an expense can trigger a budget alert), so a few rounds run in one call. Commits as it goes."""
    total = {"processed": 0, "failed": 0, "quarantined": 0}
    for _ in range(rounds):
        stats = _process_round(db, limit)
        for k in total:
            total[k] += stats[k]
        if stats["processed"] == 0:
            break
    return total


def _process_round(db: Session, limit: int) -> dict:
    from app.models import Event

    rows = db.scalars(
        select(Event)
        .where(or_(Event.status == "pending", (Event.status == "failed") & (Event.attempts < MAX_ATTEMPTS)))
        .order_by(Event.occurred_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    ).all()
    stats = {"processed": 0, "failed": 0, "quarantined": 0}
    for ev in rows:
        try:
            with db.begin_nested():
                for h in handlers_for(ev.type):
                    h(db, ev)
            ev.status, ev.processed_at, ev.last_error = "processed", datetime.now(UTC), ""
            stats["processed"] += 1
        except Exception as exc:  # handler bug or bad data: keep the event, record why
            ev.attempts += 1
            ev.last_error = f"{type(exc).__name__}: {exc}"[:300]
            ev.status = "quarantined" if ev.attempts >= MAX_ATTEMPTS else "failed"
            stats["quarantined" if ev.status == "quarantined" else "failed"] += 1
            log.warning("event %s (%s) failed: %s", ev.id, ev.type, type(exc).__name__)
    db.commit()
    return stats
