"""Swiggy Crave AI: conversational discovery on top of the decision engine.

Pipeline per message:
 1 receive text -> 2 extract structured intent (LLM if configured, else rules) -> 3 Food DNA
 -> 4 Pocket context -> 5 catalogue + Last Call deals -> 6 hard constraints -> 7 rank
 -> 8 explanation -> 9 persist + return cards -> 10 feedback / selection endpoints.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.errors import AppError, not_found
from app.core.security import chat_limiter, client_key, current_user
from app.integrations import llm_provider
from app.models import Conversation, ConversationMessage, Expense, FoodItem, Recommendation, RecommendationFeedback, User
from app.services import ai_quota, budget_engine
from app.services.availability_engine import resolve_now
from app.services.catalogue import active_deals, item_availability, saved_ids, serialize_item
from app.services.intent import CraveIntent, parse_rule_based
from app.services.preference_engine import CUISINE_LABELS
from app.services.recommendation import RankResult, persist, rank

router = APIRouter(prefix="/api/crave", tags=["crave-ai"])


class MessageIn(BaseModel):
    content: str = Field(min_length=2, max_length=500)
    at: str | None = Field(default=None, max_length=40, description="Simulated campus time for demos, e.g. 23:45")


class ConversationPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    is_saved: bool | None = None


class FeedbackIn(BaseModel):
    vote: Literal["up", "down"]
    comment: str = Field(default="", max_length=300)


class SelectIn(BaseModel):
    log_expense: bool = True
    at: str | None = None


def _owned_conversation(db: Session, user: User, cid: uuid.UUID) -> Conversation:
    conv = db.scalar(select(Conversation).where(Conversation.id == cid, Conversation.user_id == user.id))
    if conv is None:
        raise not_found("Conversation")
    return conv


def _conv_summary(c: Conversation, preview: str | None = None) -> dict:
    return {"id": str(c.id), "title": c.title, "is_saved": c.is_saved, "updated_at": c.updated_at.isoformat(), "created_at": c.created_at.isoformat(), "preview": preview}


def _message_payload(m: ConversationMessage, db: Session, user: User, now: datetime) -> dict:
    data = {"id": str(m.id), "role": m.role, "content": m.content, "intent": m.intent, "meta": m.meta, "created_at": m.created_at.isoformat(), "recommendations": []}
    if m.role == "assistant" and m.recommendations:
        saved = saved_ids(db, user.id)
        deals = active_deals(db, now)
        for rec in m.recommendations:
            item = rec.food_item
            card = serialize_item(item, item_availability(item, now), saved=item.id in saved, deal=deals.get(item.id))
            card["match"] = {"score": rec.score, "percent": round(rec.score * 100), "breakdown": rec.breakdown, "reasons": rec.reasons, "effective_price": (deals[item.id]["price"] if item.id in deals else float(item.price))}
            card["recommendation_id"] = str(rec.id)
            card["feedback"] = rec.feedback.vote if rec.feedback else None
            data["recommendations"].append(card)
    return data


def _live_section(db: Session, user: User, intent: CraveIntent, cap) -> dict | None:
    """Live Swiggy dishes near campus (MCP mode only), with the student's hard rules applied."""
    from app.models import FoodPreference
    from app.services import live_swiggy
    from app.services.preference_engine import DnaView

    if not live_swiggy.enabled():
        return None
    dna = DnaView.from_model(db.scalar(select(FoodPreference).where(FoodPreference.user_id == user.id)))
    res = live_swiggy.live_dishes(intent, diet_type=dna.diet_type, allergies=dna.allergies, dislikes=dna.dislikes,
                                  cap=cap, limit=3, preferred_cuisines=dna.cuisines)
    return res.payload()


def _template_explanation(intent: CraveIntent, result: RankResult) -> str:
    if not result.items:
        return ""
    top = result.items[0]
    parts = []
    want = []
    if intent.flavours:
        want.append(" and ".join(intent.flavours))
    if intent.cuisines:
        want.append(", ".join(CUISINE_LABELS.get(c, c) for c in intent.cuisines))
    lead = f"Here are {len(result.items)} {' '.join(want) + ' ' if want else ''}picks"
    if result.price_cap:
        src = {"request": "your limit", "pocket": "what is left in today's Pocket budget", "food_dna": "your usual range"}.get(result.price_cap_source or "", "your budget")
        lead += f" within ₹{result.price_cap:.0f} ({src})"
    parts.append(lead + ".")
    open_n = sum(1 for i in result.items if i["availability"]["is_open"])
    parts.append(f"{open_n} of them {'is' if open_n == 1 else 'are'} open at {result.context['local_time']} on the demo schedule.")
    p = top.get("nutrition") or {}
    detail = f"Top match: {top['name']} from {top['restaurant']['name']} at ₹{top['match']['effective_price']:.0f}"
    if p:
        detail += f", about {p['calories']} kcal and {p['protein_g']:.0f} g protein (estimated)"
    parts.append(detail + ".")
    deals = [i for i in result.items if i.get("deal")]
    if deals:
        parts.append(f"{len(deals)} {'has' if len(deals) == 1 else 'have'} a Last Call discount right now.")
    return " ".join(parts)


def _no_result_reply(result: RankResult, intent: CraveIntent) -> str:
    reasons = []
    ex = result.excluded
    if ex.get("price"):
        reasons.append(f"{ex['price']} were above ₹{intent.max_price}")
    if ex.get("closed"):
        reasons.append(f"{ex['closed']} are closed at {result.context['local_time']}")
    if ex.get("allergy") or ex.get("diet") or ex.get("dislike"):
        reasons.append(f"{ex.get('allergy', 0) + ex.get('diet', 0) + ex.get('dislike', 0)} did not fit your diet, allergies or dislikes")
    why = "; ".join(reasons) or "nothing matched every filter"
    return f"I couldn't find a dish that fits all of that ({why}). Try raising the budget a little, or drop the 'right now' condition."


def _follow_ups(intent: CraveIntent, result: RankResult) -> list[str]:
    ups = []
    if intent.max_price and intent.max_price > 80:
        ups.append(f"Anything under ₹{max(60, intent.max_price - 50)}?")
    if intent.nutrition_priority != "high_protein":
        ups.append("Show me the high-protein options")
    if "spicy" not in intent.flavours:
        ups.append("Make it spicier")
    if intent.availability != "open_now":
        ups.append("Only places open right now")
    ups.append("Something similar to my favourites")
    return ups[:3]


@router.get("/conversations")
def list_conversations(saved_only: bool = False, db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = select(Conversation).where(Conversation.user_id == user.id)
    if saved_only:
        q = q.where(Conversation.is_saved.is_(True))
    convs = list(db.scalars(q.order_by(Conversation.updated_at.desc()).limit(50)))
    previews = {}
    if convs:
        rows = db.execute(
            select(ConversationMessage.conversation_id, ConversationMessage.content)
            .where(ConversationMessage.conversation_id.in_([c.id for c in convs]), ConversationMessage.role == "user")
            .order_by(ConversationMessage.created_at.desc())
        ).all()
        for cid, content in rows:
            previews.setdefault(cid, content)
    return {"conversations": [_conv_summary(c, previews.get(c.id)) for c in convs]}


@router.post("/conversations", status_code=201)
def create_conversation(db: Session = Depends(get_db), user: User = Depends(current_user)):
    conv = Conversation(user_id=user.id, title="New craving")
    db.add(conv)
    db.commit()
    return {"conversation": _conv_summary(conv)}


@router.get("/conversations/{cid}")
def get_conversation(cid: uuid.UUID, at: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    conv = _owned_conversation(db, user, cid)
    now = resolve_now(at)
    msgs = list(
        db.scalars(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conv.id)
            .options(
                selectinload(ConversationMessage.recommendations).selectinload(Recommendation.food_item).selectinload(FoodItem.restaurant),
                selectinload(ConversationMessage.recommendations).selectinload(Recommendation.food_item).selectinload(FoodItem.nutrition),
                selectinload(ConversationMessage.recommendations).selectinload(Recommendation.feedback),
            )
            .order_by(ConversationMessage.created_at)
        )
    )
    # schedules for availability
    for m in msgs:
        for r in m.recommendations:
            _ = r.food_item.restaurant.schedules
    return {"conversation": _conv_summary(conv), "messages": [_message_payload(m, db, user, now) for m in msgs]}


@router.patch("/conversations/{cid}")
def patch_conversation(cid: uuid.UUID, body: ConversationPatch, db: Session = Depends(get_db), user: User = Depends(current_user)):
    conv = _owned_conversation(db, user, cid)
    if body.title is not None:
        conv.title = body.title.strip()
    if body.is_saved is not None:
        conv.is_saved = body.is_saved
    db.commit()
    return {"conversation": _conv_summary(conv)}


@router.delete("/conversations/{cid}", status_code=204)
def delete_conversation(cid: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    conv = _owned_conversation(db, user, cid)
    db.delete(conv)
    db.commit()


@router.post("/conversations/{cid}/messages", status_code=201)
def send_message(
    cid: uuid.UUID, body: MessageIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    chat_limiter.check(f"chat:{user.id}")
    conv = _owned_conversation(db, user, cid)
    now = resolve_now(body.at)
    text = body.content.strip()

    # 2. intent: LLM structured output when configured and within today's AI budget, rules otherwise
    engine = "rule_based"
    intent = None
    ai_limited = None
    if ai_quota.llm_enabled():
        ai_limited = ai_quota.try_reserve(db, client_key(request))
        if ai_limited is None:
            intent = llm_provider.extract_intent(text)
    if intent is not None:
        engine = "llm"
    else:
        intent = parse_rule_based(text)
    # "I have only ₹100 left" -> cap at the smaller of what they said and what Pocket says is left today
    if intent.use_remaining_budget and intent.max_price:
        pocket = budget_engine.snapshot(db, user.id, now)
        if pocket.remaining_today is not None and pocket.remaining_today > 0:
            intent.max_price = int(min(intent.max_price, pocket.remaining_today))

    # 3-7. Food DNA, Pocket, catalogue, Last Call, constraints, ranking
    result = rank(db, user, intent, now, limit=5)
    live = _live_section(db, user, intent, result.price_cap)
    from app.services import live_swiggy

    # 8. explanation (LLM only rephrases facts we pass it)
    if result.items:
        facts = [
            {
                "name": i["name"], "restaurant": i["restaurant"]["name"], "cuisine": i["cuisine"], "price_inr": i["match"]["effective_price"],
                "last_call_deal": bool(i.get("deal")), "open_now": i["availability"]["is_open"],
                "estimated_calories": (i.get("nutrition") or {}).get("calories"),
                "estimated_protein_g": (i.get("nutrition") or {}).get("protein_g"), "why": i["match"]["reasons"],
            }
            for i in result.items[:3]
        ]
        explanation = (llm_provider.explain(text, facts, {"local_time": result.context["local_time"], "price_cap": result.price_cap}) if engine == "llm" else None) or _template_explanation(intent, result)
    else:
        explanation = _no_result_reply(result, intent)
    if live and live["dishes"]:
        top = live["dishes"][0]
        explanation += (f" Live on Swiggy near campus: {top['name']} from {top['restaurant']['name']} at {live_swiggy.inr(top['price'])}"
                        + (f", delivering in about {top['delivery_minutes']:.0f} min." if top.get("delivery_minutes") else "."))

    if conv.title == "New craving":
        conv.title = text[:60] + ("…" if len(text) > 60 else "")
    user_msg = ConversationMessage(conversation_id=conv.id, role="user", content=text)
    db.add(user_msg)
    db.flush()
    assistant = ConversationMessage(
        conversation_id=conv.id,
        role="assistant",
        content=explanation,
        intent=intent.model_dump(),
        meta={
            "engine": engine,
            "ai_notice": ai_quota.NOTICES[ai_limited] if ai_limited else None,
            "chips": intent.summary_chips(),
            "pipeline": {"considered": result.considered, "excluded": result.excluded, "returned": len(result.items)},
            "context": result.context,
            "price_cap": result.price_cap,
            "price_cap_source": result.price_cap_source,
            "follow_ups": _follow_ups(intent, result),
            "live": live,
        },
    )
    db.add(assistant)
    db.flush()
    cards = persist(db, user.id, result, "crave_ai", assistant.id)
    conv.updated_at = func.now()
    db.commit()

    return {
        "conversation": _conv_summary(conv),
        "user_message": {"id": str(user_msg.id), "role": "user", "content": text, "created_at": user_msg.created_at.isoformat()},
        "assistant_message": {
            "id": str(assistant.id), "role": "assistant", "content": explanation, "intent": assistant.intent,
            "meta": assistant.meta, "created_at": assistant.created_at.isoformat(),
            "recommendations": [{**c, "feedback": None} for c in cards],
        },
    }


def _owned_recommendation(db: Session, user: User, rid: uuid.UUID) -> Recommendation:
    rec = db.scalar(select(Recommendation).where(Recommendation.id == rid, Recommendation.user_id == user.id))
    if rec is None:
        raise not_found("Recommendation")
    return rec


@router.post("/recommendations/{rid}/feedback")
def feedback(rid: uuid.UUID, body: FeedbackIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    rec = _owned_recommendation(db, user, rid)
    fb = db.scalar(select(RecommendationFeedback).where(RecommendationFeedback.recommendation_id == rec.id))
    if fb is None:
        fb = RecommendationFeedback(recommendation_id=rec.id, user_id=user.id, vote=body.vote, comment=body.comment)
        db.add(fb)
    elif fb.vote == "chosen":
        raise AppError(409, "already_chosen", "You already picked this dish.")
    else:
        fb.vote, fb.comment = body.vote, body.comment
    db.commit()
    return {"feedback": {"vote": fb.vote}}


@router.post("/recommendations/{rid}/select")
def select_recommendation(rid: uuid.UUID, body: SelectIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Student picks a dish: records the choice and (optionally) logs the spend in Pocket."""
    rec = _owned_recommendation(db, user, rid)
    now = resolve_now(body.at)
    item = db.get(FoodItem, rec.food_item_id)
    assert item is not None
    deal = active_deals(db, now).get(item.id)
    price = Decimal(str(deal["price"])) if deal else Decimal(item.price)
    fb = db.scalar(select(RecommendationFeedback).where(RecommendationFeedback.recommendation_id == rec.id))
    if fb and fb.vote == "chosen":
        raise AppError(409, "already_chosen", "You already picked this dish.")
    if fb is None:
        db.add(RecommendationFeedback(recommendation_id=rec.id, user_id=user.id, vote="chosen"))
    else:
        fb.vote = "chosen"
    expense_id = None
    if body.log_expense:
        exp = Expense(
            user_id=user.id, amount=price, category="late_night" if now.hour >= 22 or now.hour < 5 else "meals",
            note=f"{item.name} (via Crave AI)", spent_at=now, source="crave_ai", food_item_id=item.id,
        )
        db.add(exp)
        db.flush()
        expense_id = str(exp.id)
    db.commit()
    return {"chosen": True, "expense_id": expense_id, "amount": float(price), "pocket": budget_engine.snapshot(db, user.id, now).__dict__ | {"month": None}}


@router.get("/recommendations/history")
def history(limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.execute(
        select(Recommendation, FoodItem).join(FoodItem, FoodItem.id == Recommendation.food_item_id)
        .where(Recommendation.user_id == user.id).order_by(Recommendation.created_at.desc()).limit(limit)
    ).all()
    return {"history": [{"id": str(r.id), "item_name": i.name, "score": round(r.score * 100), "created_at": r.created_at.isoformat(), "source": r.source} for r, i in rows]}
