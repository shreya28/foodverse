"""Daily budget for LLM-backed Crave AI answers, so a shared demo can't exhaust free-tier quotas.

Counts live in Postgres (not memory) because serverless instances don't share memory. Visitors are
identified by a keyed hash of their IP: the raw address is never stored. Rows older than a week are
pruned on the first message of each day.
"""

import hashlib
import hmac
from datetime import datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AiUsage

IST = ZoneInfo("Asia/Kolkata")
SITE_KEY = "all"

Limited = Literal["visitor", "site"]

NOTICES: dict[str, str] = {
    "visitor": "You've used today's AI-assisted answers. Until midnight, Crave AI uses its built-in rules: "
    "same catalogue and prices, simpler wording.",
    "site": "FoodVerse has used today's AI allowance. Until midnight, Crave AI uses its built-in rules: "
    "same catalogue and prices, simpler wording.",
}


def llm_enabled() -> bool:
    return get_settings().llm_enabled


def visitor_key(ip: str) -> str:
    digest = hmac.new(get_settings().jwt_secret.encode(), ip.encode(), hashlib.sha256).hexdigest()
    return "v:" + digest[:40]


def _bump(db: Session, day, key: str) -> int:
    stmt = (
        insert(AiUsage)
        .values(day=day, key=key, count=1)
        .on_conflict_do_update(index_elements=[AiUsage.day, AiUsage.key], set_={"count": AiUsage.count + 1})
        .returning(AiUsage.count)
    )
    return db.execute(stmt).scalar_one()


def try_reserve(db: Session, ip: str) -> Limited | None:
    """Count one AI-assisted message. Returns None if allowed, otherwise which limit was hit.

    Commits straight away so the counter rows are not locked while the LLM call runs.
    """
    s = get_settings()
    today = datetime.now(IST).date()
    try:
        if _bump(db, today, visitor_key(ip)) > s.ai_visitor_daily_limit:
            return "visitor"
        site = _bump(db, today, SITE_KEY)
        if site == 1:
            db.execute(delete(AiUsage).where(AiUsage.day < today - timedelta(days=7)))
        return "site" if site > s.ai_daily_limit else None
    finally:
        db.commit()
