"""Munchi API: chat (streamed as server-sent events), conversation history, the guided tour, and the
admin controls for LLM providers.

Every student route needs a signed-in session. Conversations are always looked up together with the
owner's user id, so one student can never read or delete another's. Admin routes use require_admin,
which answers 404 to everyone else, and every admin change is written to the audit log.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import case, delete, func, select
from sqlalchemy.orm import Session

from app.core import database
from app.core.admin import audit, require_admin
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import chat_limiter, client_key, current_user
from app.models import LlmCall, MunchiConversation, MunchiMessage, MunchiSetting
from app.munchi import knowledge, orchestrator, providers
from app.services import ai_quota

log = logging.getLogger("foodverse.munchi")

router = APIRouter(prefix="/api/munchi", tags=["munchi"])
admin = APIRouter(prefix="/api/v1/admin/munchi", tags=["munchi-admin"])

PRIORITY_KEY = "provider_priority"


# ------------------------------------------------------------------ helpers


def _priority(db: Session) -> list[str] | None:
    row = db.get(MunchiSetting, PRIORITY_KEY)
    order = (row.value or {}).get("order") if row else None
    return [p for p in order if p in providers.ADAPTERS] if order else None


def _reserve(db: Session, ip: str) -> bool:
    """Count one Munchi message against Munchi's own daily allowance (separate from Crave AI's)."""
    s = get_settings()
    today = datetime.now(ai_quota.IST).date()
    try:
        if ai_quota._bump(db, today, "munchi:" + ai_quota.visitor_key(ip)[:70]) > s.munchi_visitor_daily_limit:
            return False
        return ai_quota._bump(db, today, "munchi:all") <= s.munchi_daily_limit
    finally:
        db.commit()


def _owned(db: Session, user_id: uuid.UUID, conversation_id: uuid.UUID) -> MunchiConversation:
    conv = db.scalar(select(MunchiConversation).where(MunchiConversation.id == conversation_id,
                                                      MunchiConversation.user_id == user_id))
    if conv is None:
        raise AppError(404, "not_found", "Conversation not found.")
    return conv


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"


KEEPALIVE_SECONDS = 10.0


def _with_keepalive(gen, every: float = KEEPALIVE_SECONDS):
    """Run a blocking event generator in a worker thread and pass its items on, sending an SSE comment
    whenever it has been quiet for `every` seconds. Proxies and browsers drop silent connections; a slow
    model (e.g. local Ollama while it plans) can be silent far longer than that."""
    import queue
    import threading

    q: queue.Queue = queue.Queue()
    done = object()

    def pump():
        try:
            for item in gen:
                q.put(item)
        except BaseException as exc:  # handed to the caller below
            q.put(exc)
        finally:
            q.put(done)

    threading.Thread(target=pump, daemon=True).start()
    while True:
        try:
            item = q.get(timeout=every)
        except queue.Empty:
            yield ": keep-alive\n\n"
            continue
        if item is done:
            return
        if isinstance(item, BaseException):
            raise item
        yield item


def _message_out(m: MunchiMessage) -> dict:
    meta = m.meta or {}
    return {"id": str(m.id), "role": m.role, "content": m.content, "created_at": m.created_at,
            "agents": meta.get("agents", []), "sources": meta.get("sources", []), "mode": meta.get("mode")}


# ------------------------------------------------------------------ student routes


class ChatIn(BaseModel):
    message: str | None = Field(default=None, min_length=1, max_length=600)
    conversation_id: uuid.UUID | None = None
    page: str | None = Field(default=None, max_length=120)
    at: str | None = Field(default=None, max_length=40, description="Simulated campus time from the demo clock")
    regenerate: bool = False

    @model_validator(mode="after")
    def _needs_text(self):
        if not self.regenerate and not (self.message or "").strip():
            raise ValueError("message is required")
        if self.regenerate and self.conversation_id is None:
            raise ValueError("conversation_id is required to regenerate")
        return self


@router.post("/chat")
def chat(body: ChatIn, request: Request, user=Depends(current_user), db: Session = Depends(get_db)):
    ip = client_key(request)
    chat_limiter.check("munchi:" + ip)

    if body.conversation_id:
        conv = _owned(db, user.id, body.conversation_id)
    else:
        title = re.sub(r"\s+", " ", body.message or "").strip()[:60] or "Chat with Munchi"
        conv = MunchiConversation(user_id=user.id, title=title)
        db.add(conv)
        db.flush()

    msgs = list(db.scalars(select(MunchiMessage).where(MunchiMessage.conversation_id == conv.id)
                           .order_by(MunchiMessage.created_at)))
    if body.regenerate:
        if msgs and msgs[-1].role == "assistant":
            db.delete(msgs.pop())
        if not msgs or msgs[-1].role != "user":
            raise AppError(409, "nothing_to_regenerate", "There is no message to answer again.")
        text = msgs[-1].content
        history = msgs[:-1]
    else:
        text = (body.message or "").strip()
        history = msgs
        db.add(MunchiMessage(conversation_id=conv.id, role="user", content=text, meta={}))
    conv.updated_at = datetime.now(UTC)
    db.commit()

    turn = orchestrator.Turn(
        message=text,
        history=[{"role": m.role, "content": m.content} for m in history][-orchestrator.HISTORY_TURNS:],
        page=knowledge.page_key(body.page), at=body.at, user_id=user.id,
        llm_allowed=bool(providers.chain(_priority(db))) and _reserve(db, ip),
        priority=_priority(db),
    )
    conv_id = conv.id

    def events():
        s = database.SessionLocal()
        outcome = orchestrator.Outcome()
        try:
            yield _sse({"type": "start", "conversation_id": str(conv_id)})
            for event in orchestrator.run(s, turn, outcome):
                yield _sse(event)
            msg = MunchiMessage(conversation_id=conv_id, role="assistant", content=outcome.text or "…", meta={
                "agents": outcome.agents, "sources": outcome.sources, "plan": outcome.plan, "mode": outcome.mode,
                "provider": outcome.provider, "unverified_citations": outcome.unverified_citations})
            s.add(msg)
            s.commit()
            yield _sse({"type": "done", "message_id": str(msg.id), "agents": outcome.agents, "sources": outcome.sources,
                        "mode": outcome.mode, "actions": outcome.actions})
        except Exception as exc:
            log.exception("Munchi chat failed (%s)", type(exc).__name__)
            s.rollback()
            yield _sse({"type": "expression", "value": "confused"})
            yield _sse({"type": "error", "value": "Munchi tripped over a noodle. Please try again in a moment."})
        finally:
            s.close()

    return StreamingResponse(_with_keepalive(events()), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


@router.get("/conversations")
def conversations(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(MunchiConversation).where(MunchiConversation.user_id == user.id)
                      .order_by(MunchiConversation.updated_at.desc()).limit(20))
    return [{"id": str(c.id), "title": c.title, "updated_at": c.updated_at} for c in rows]


@router.get("/conversations/{conversation_id}")
def conversation(conversation_id: uuid.UUID, user=Depends(current_user), db: Session = Depends(get_db)):
    conv = _owned(db, user.id, conversation_id)
    return {"id": str(conv.id), "title": conv.title, "messages": [_message_out(m) for m in conv.messages]}


@router.delete("/conversations/{conversation_id}", status_code=204)
def clear(conversation_id: uuid.UUID, user=Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, user.id, conversation_id))
    db.commit()


@router.get("/status")
def status(user=Depends(current_user), db: Session = Depends(get_db)):
    """Whether Munchi can use an AI model right now. No provider names or settings are exposed."""
    return {"mode": "ai" if providers.chain(_priority(db)) else "offline"}


def _short(paragraph: str) -> str:
    body = paragraph.split("):", 1)[-1].strip()
    sentences = re.split(r"(?<=[.!?])\s+", body)
    text = " ".join(sentences[:2])
    return text[:1].upper() + text[1:]


@router.get("/tour")
def tour(user=Depends(current_user)):
    """Guided tour steps, built from the site map in Munchi's knowledge base. `target` names a
    data-tour attribute in the page; steps whose element is not on screen are skipped by the browser."""
    from app.munchi.tour import steps

    return {"steps": steps(_short)}


# ------------------------------------------------------------------ admin routes


class PriorityIn(BaseModel):
    order: list[str] = Field(min_length=1, max_length=len(providers.ADAPTERS))


@admin.get("/providers")
def admin_providers(_=Depends(require_admin), db: Session = Depends(get_db)):
    since = datetime.now(UTC) - timedelta(days=7)
    usage = db.execute(
        select(LlmCall.provider, func.count(), func.sum(case((LlmCall.ok, 1), else_=0)),
               func.coalesce(func.sum(LlmCall.input_tokens), 0), func.coalesce(func.sum(LlmCall.output_tokens), 0),
               func.coalesce(func.sum(LlmCall.est_cost_usd), 0.0), func.avg(LlmCall.latency_ms))
        .where(LlmCall.created_at >= since, LlmCall.prompt.like("munchi_%"))
        .group_by(LlmCall.provider)).all()
    return {
        "priority": providers.priority(_priority(db)),
        "default_priority": providers.priority(None),
        "providers": providers.health(_priority(db)),
        "usage_7d": [{"provider": p, "calls": n, "ok": ok, "input_tokens": i, "output_tokens": o,
                      "est_cost_usd": round(float(c), 4), "avg_latency_ms": int(lat or 0)}
                     for p, n, ok, i, o, c, lat in usage],
    }


@admin.put("/providers")
def admin_set_priority(body: PriorityIn, actor=Depends(require_admin), db: Session = Depends(get_db)):
    order = [p.strip().lower() for p in body.order]
    unknown = [p for p in order if p not in providers.ADAPTERS]
    if unknown or len(set(order)) != len(order):
        raise AppError(422, "invalid_priority", "Use each known provider at most once: " + ", ".join(providers.ADAPTERS))
    row = db.get(MunchiSetting, PRIORITY_KEY) or MunchiSetting(key=PRIORITY_KEY)
    row.value = {"order": order}
    db.add(row)
    audit(db, actor.id, "munchi.provider_priority", target=",".join(order))
    db.commit()
    providers.reset_cooldowns()
    return {"priority": order}


@admin.delete("/providers", status_code=204)
def admin_reset_priority(actor=Depends(require_admin), db: Session = Depends(get_db)):
    db.execute(delete(MunchiSetting).where(MunchiSetting.key == PRIORITY_KEY))
    audit(db, actor.id, "munchi.provider_priority_reset")
    db.commit()
