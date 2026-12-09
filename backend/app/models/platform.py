"""Platform tables: admin audit, the event store, pipeline runs and LLM call records.

These sit beside the operational tables in `app.models`. Nothing here stores message text,
prompts or replies: LLM calls are recorded as metadata (provider, prompt version, tokens, latency).
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, SmallInteger, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _uuid() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AdminAuditLog(Base):
    """Every administrative action: who, what, on which target, and the outcome."""

    __tablename__ = "admin_audit_log"
    id: Mapped[uuid.UUID] = _uuid()
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    target: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = _now()
    __table_args__ = (Index("ix_audit_created", "created_at"),)


EVENT_STATUSES = ("pending", "processed", "failed", "quarantined")


class Event(Base):
    """Append-only domain event. Personal events are deleted with the account (ON DELETE CASCADE)."""

    __tablename__ = "events"
    id: Mapped[uuid.UUID] = _uuid()
    type: Mapped[str] = mapped_column(String(40), nullable=False)
    schema_version: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    occurred_at: Mapped[datetime] = _now()
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    entity_type: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # Optional idempotency key: a second event with the same key is dropped as a duplicate.
    dedupe_key: Mapped[str | None] = mapped_column(String(120), unique=True)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    last_error: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint(f"status IN {EVENT_STATUSES}", name="ck_event_status"),
        Index("ix_events_type_time", "type", "occurred_at"),
        Index("ix_events_user_time", "user_id", "occurred_at"),
        Index("ix_events_pending", "occurred_at", postgresql_where=text("status IN ('pending','failed')")),
    )


RUN_STATUSES = ("running", "succeeded", "failed", "abandoned")


class PipelineRun(Base):
    """One execution of a registered pipeline (ingestion, aggregation, training, monitoring...)."""

    __tablename__ = "pipeline_runs"
    id: Mapped[uuid.UUID] = _uuid()
    pipeline: Mapped[str] = mapped_column(String(60), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="running")
    trigger: Mapped[str] = mapped_column(String(12), nullable=False)
    attempt: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    retry_of: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pipeline_runs.id", ondelete="SET NULL"))
    started_at: Mapped[datetime] = _now()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    stats: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    error: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    __table_args__ = (
        CheckConstraint(f"status IN {RUN_STATUSES}", name="ck_run_status"),
        CheckConstraint("trigger IN ('schedule','admin','cli','retry','test')", name="ck_run_trigger"),
        Index("ix_runs_pipeline_started", "pipeline", "started_at"),
    )


class LlmCall(Base):
    """Metadata for one LLM request. No prompt or reply text is stored."""

    __tablename__ = "llm_calls"
    id: Mapped[uuid.UUID] = _uuid()
    created_at: Mapped[datetime] = _now()
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    prompt: Mapped[str] = mapped_column(String(40), nullable=False)
    prompt_version: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    ok: Mapped[bool] = mapped_column(nullable=False)
    error: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    est_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    __table_args__ = (Index("ix_llm_calls_created", "created_at"),)
