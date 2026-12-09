"""Client-reported interaction events (views, clicks, dismissals) for the signed-in student only."""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import not_found
from app.core.security import current_user
from app.events import EventType, emit

router = APIRouter(prefix="/api/v1/events", tags=["events"])


class ClientEventIn(BaseModel):
    type: Literal["FOOD_VIEWED", "RECOMMENDATION_CLICKED", "RECOMMENDATION_DISMISSED"]
    food_item_id: uuid.UUID | None = None
    recommendation_id: uuid.UUID | None = None
    source: Literal["discover", "crave_ai", "home", "nutrilens", "food_dna"] = "discover"


@router.post("", status_code=202)
def record(body: ClientEventIn, db: Session = Depends(get_db), user=Depends(current_user)):
    from app.models import FoodItem, Recommendation

    t = EventType(body.type)
    if t is EventType.FOOD_VIEWED:
        if body.food_item_id is None or db.get(FoodItem, body.food_item_id) is None:
            raise not_found("Food item")
        bucket = datetime.now(UTC).strftime("%Y%m%d%H") + str(datetime.now(UTC).minute // 10)
        accepted = emit(
            db, t, {"food_item_id": body.food_item_id, "source": body.source}, user_id=user.id,
            entity_type="food_item", entity_id=body.food_item_id,
            dedupe_key=f"view:{user.id}:{body.food_item_id}:{bucket}",  # one view per item per 10 minutes
        )
    else:
        rec = db.get(Recommendation, body.recommendation_id) if body.recommendation_id else None
        if rec is None or rec.user_id != user.id:  # never accept events about another student's data
            raise not_found("Recommendation")
        payload = {"recommendation_id": rec.id, "food_item_id": rec.food_item_id, "rank": rec.rank,
                   "score": rec.score, "source": rec.source, "model_version": (rec.breakdown or {}).get("model_version", "rules-v1")}
        accepted = emit(db, t, payload, user_id=user.id, entity_type="recommendation", entity_id=rec.id,
                        dedupe_key=f"{t.value.lower()}:{rec.id}")
    db.commit()
    return {"accepted": accepted}
