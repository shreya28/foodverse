"""The Student Food Decision Engine.

    S = wP*P + wB*B + wA*A + wN*N      (default 0.35 / 0.25 / 0.20 / 0.20, configurable)

When an approved (production) ML recommender exists, the preference component blends the rule
score with the learned personal score: P = (1 - b) * P_rules + b * P_ml (b = ML_BLEND). The model
only reorders items that already passed every hard constraint.

Hard constraints (diet, allergies, dislikes, explicit price ceiling, explicit "open now")
are applied first; only the surviving items are scored. All facts come from the database.
"""

import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import FoodItem, FoodPreference, Recommendation, RecommendationFeedback, SavedFoodItem, User
from app.services import budget_engine
from app.services.availability_engine import SLOT_LABELS, availability_score, meal_slot
from app.services.catalogue import active_deals, item_availability, load_items, saved_ids, serialize_item
from app.services.intent import CraveIntent
from app.services.preference_engine import DnaView, hard_constraint_violation, nutrition_score, preference_score


ML_BLEND = 0.5


@dataclass
class RankResult:
    items: list[dict]
    considered: int
    excluded: dict[str, int]
    price_cap: float | None
    price_cap_source: str | None
    slot: str
    context: dict = field(default_factory=dict)


def favourite_profile(db: Session, user_id: uuid.UUID) -> dict:
    """Cuisines/categories the student has saved or chosen: a light behavioural signal."""
    saved = db.scalars(select(FoodItem).join(SavedFoodItem, SavedFoodItem.food_item_id == FoodItem.id).where(SavedFoodItem.user_id == user_id))
    chosen = db.scalars(
        select(FoodItem)
        .join(Recommendation, Recommendation.food_item_id == FoodItem.id)
        .join(RecommendationFeedback, RecommendationFeedback.recommendation_id == Recommendation.id)
        .where(RecommendationFeedback.user_id == user_id, RecommendationFeedback.vote.in_(("up", "chosen")))
    )
    items = list(saved) + list(chosen)
    return {
        "cuisines": Counter(i.cuisine for i in items),
        "categories": set(i.category for i in items),
    }


def budget_score(price: float, cap: float, dna: DnaView) -> float:
    if cap <= 0:
        return 0.0
    if price > cap:
        return max(0.0, 0.3 * (1 - (price - cap) / cap))
    s = 1 - 0.55 * (price / cap)  # cheaper is better for a student, but never zero inside the cap
    if dna.budget_min <= price <= dna.budget_max:
        s += 0.1
    return min(1.0, s)


def rank(
    db: Session,
    user: User,
    intent: CraveIntent,
    now: datetime,
    *,
    limit: int = 6,
    candidates: list[FoodItem] | None = None,
    diversify: bool = True,
    use_ml: bool = True,
) -> RankResult:
    s = get_settings()
    pref = db.scalar(select(FoodPreference).where(FoodPreference.user_id == user.id))
    dna = DnaView.from_model(pref)
    ml = None
    if use_ml and s.ml_ranking_enabled:
        from app.ml.recommendation.service import scores_for

        ml = scores_for(db, user.id, dna.cuisines, [])
    pocket = budget_engine.snapshot(db, user.id, now)
    slot = meal_slot(now)
    deals = active_deals(db, now)
    saved = saved_ids(db, user.id)
    fav = favourite_profile(db, user.id)
    priority = intent.nutrition_priority or dna.nutrition_priority

    # Price ceiling: explicit request > what is left today > Food DNA comfort range
    # A cap of ₹0 (today's Pocket target used up) is a real cap: nothing fits, never "no limit".
    hard_cap: float | None = float(intent.max_price) if intent.max_price is not None else None
    soft_cap: float | None = None
    cap_source = "request" if hard_cap is not None else None
    if hard_cap is None:
        pocket_cap = budget_engine.meal_cap(pocket)
        if pocket_cap is not None and pocket_cap > 0:
            soft_cap, cap_source = min(pocket_cap, float(dna.budget_max) * 1.5), "pocket"
        else:
            soft_cap, cap_source = float(dna.budget_max), "food_dna"
    cap = hard_cap or soft_cap or 200.0

    excluded: Counter[str] = Counter()
    scored: list[tuple[float, dict, FoodItem]] = []
    pool = candidates if candidates is not None else load_items(db)
    for item in pool:
        why = hard_constraint_violation(item, dna, intent)
        if why:
            excluded[why] += 1
            continue
        deal = deals.get(item.id)
        effective_price = deal["price"] if deal else float(item.price)
        if hard_cap is not None and effective_price > hard_cap:
            excluded["price"] += 1
            continue
        # An explicit "spicy" or "mild" request is a requirement, not a nudge.
        if "spicy" in intent.flavours and item.spice_level < 3:
            excluded["not_spicy"] += 1
            continue
        if "mild" in intent.flavours and item.spice_level > 2:
            excluded["too_spicy"] += 1
            continue
        av = item_availability(item, now)
        if intent.availability == "open_now" and not av.is_open:
            excluded["closed"] += 1
            continue

        P, reasons = preference_score(item, dna, intent, fav)
        ml_part = None
        if ml is not None and item.id in ml.scores:
            from app.ml.recommendation.service import factor_reason

            ml_part = ml.scores[item.id]
            P = (1 - ML_BLEND) * P + ML_BLEND * ml_part
            why = factor_reason(ml.factors[item.id], ml.cold_start)
            if why:
                reasons.append(why)
        B = budget_score(effective_price, cap, dna)
        A = availability_score(av) * (1.0 if slot in item.meal_slots else 0.75)
        N, n_reason = nutrition_score(item, priority)
        S = s.weight_preference * P + s.weight_budget * B + s.weight_availability * A + s.weight_nutrition * N

        if deal:
            reasons.append(f"Last Call deal: ₹{deal['price']:.0f} instead of ₹{deal['original_price']:.0f}")
        elif effective_price <= cap:
            reasons.append(f"₹{effective_price:.0f}, within your ₹{cap:.0f} {'limit' if hard_cap else 'budget'}")
        if av.is_open:
            reasons.append(av.label)
        if n_reason:
            reasons.append(n_reason)

        match = {
            "score": round(S, 4),
            "percent": round(S * 100),
            "breakdown": {"preference": round(P, 3), "budget": round(B, 3), "availability": round(A, 3), "nutrition": round(N, 3),
                          **({"ml_personal": round(ml_part, 3), "model_version": ml.model_version} if ml_part is not None else {})},
            "weights": {"preference": s.weight_preference, "budget": s.weight_budget, "availability": s.weight_availability, "nutrition": s.weight_nutrition},
            "reasons": reasons[:4],
            "effective_price": effective_price,
        }
        scored.append((S, serialize_item(item, av, saved=item.id in saved, deal=deal, match=match), item))

    scored.sort(key=lambda t: (-t[0], t[2].price))
    # Light diversity: at most two dishes from the same restaurant in the top results
    picked, per_restaurant = [], Counter()
    for S, data, item in scored:
        if diversify and per_restaurant[item.restaurant_id] >= 2:
            continue
        picked.append(data)
        per_restaurant[item.restaurant_id] += 1
        if len(picked) >= limit:
            break

    return RankResult(
        items=picked,
        considered=len(pool),
        excluded=dict(excluded),
        price_cap=round(cap, 2),
        price_cap_source=cap_source,
        slot=slot,
        context={
            "slot": slot,
            "slot_label": SLOT_LABELS[slot],
            "local_time": now.strftime("%H:%M"),
            "nutrition_priority": priority,
            "diet_type": dna.diet_type,
            "allergies": dna.allergies,
            "remaining_today": pocket.remaining_today,
            "remaining_month": pocket.remaining_month if pocket.has_budget else None,
            "has_budget": pocket.has_budget,
        },
    )


def persist(db: Session, user_id: uuid.UUID, result: RankResult, source: str, message_id: uuid.UUID | None = None) -> list[dict]:
    """Store recommendations shown to the student and attach their ids to the payload."""
    out = []
    for rank_no, data in enumerate(result.items, start=1):
        rec = Recommendation(
            user_id=user_id,
            food_item_id=uuid.UUID(data["id"]),
            message_id=message_id,
            source=source,
            rank=rank_no,
            score=min(1.0, max(0.0, data["match"]["score"])),
            breakdown=data["match"]["breakdown"],
            reasons=[r[:200] for r in data["match"]["reasons"]],
            surplus_listing_id=uuid.UUID(data["deal"]["listing_id"]) if data.get("deal") else None,
        )
        db.add(rec)
        db.flush()
        out.append({**data, "recommendation_id": str(rec.id)})
    return out
