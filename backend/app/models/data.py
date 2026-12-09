"""Data engineering tables, kept in their own PostgreSQL schemas.

  public     operational layer (users, catalogue, budgets, expenses, reservations, experiences)
  ingest     ingestion bookkeeping: record fingerprints, quarantined records, schema observations
  analytics  aggregates derived from events and operational rows (rebuildable at any time)
  features   ML feature layer (user, item and user-item features; feature statistics)

Everything in `analytics` and `features` is derived: it can be dropped and rebuilt from the
operational layer and the event store by running the pipelines again.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, SmallInteger, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

SCHEMAS = ("ingest", "analytics", "features", "ml", "rag", "agents")


def _uuid() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# ---------------------------------------------------------------- ingest


class IngestedRecord(Base):
    """Fingerprint of the last accepted version of each source record (duplicate / change detection)."""

    __tablename__ = "ingested_records"
    __table_args__ = {"schema": "ingest"}
    source: Mapped[str] = mapped_column(String(40), primary_key=True)
    natural_key: Mapped[str] = mapped_column(String(160), primary_key=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    contract_version: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    first_seen_at: Mapped[datetime] = _now()
    last_seen_at: Mapped[datetime] = _now()
    last_changed_at: Mapped[datetime] = _now()


class QuarantinedRecord(Base):
    """A record that failed validation. Kept (not dropped) so it can be fixed and reprocessed."""

    __tablename__ = "quarantined_records"
    id: Mapped[uuid.UUID] = _uuid()
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    natural_key: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    raw: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str] = mapped_column(String(30), nullable=False)  # validation | schema_breaking | apply_error
    errors: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="open")
    created_at: Mapped[datetime] = _now()
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("status IN ('open','reprocessed','discarded')", name="ck_quarantine_status"),
        Index("ix_quarantine_source_status", "source", "status"),
        {"schema": "ingest"},
    )


class SchemaObservation(Base):
    """A field difference between incoming data and its contract. Never applied to the database
    automatically: breaking changes wait for an administrator's decision."""

    __tablename__ = "schema_observations"
    id: Mapped[uuid.UUID] = _uuid()
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    field: Mapped[str] = mapped_column(String(80), nullable=False)
    change: Mapped[str] = mapped_column(String(20), nullable=False)  # added | missing_required | type_changed
    breaking: Mapped[bool] = mapped_column(nullable=False)
    sample: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="pending")
    seen_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    first_seen_at: Mapped[datetime] = _now()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    __table_args__ = (
        CheckConstraint("status IN ('pending','accepted','rejected')", name="ck_schema_obs_status"),
        Index("uq_schema_obs", "source", "field", "change", unique=True),
        {"schema": "ingest"},
    )


class ApprovalRequest(Base):
    """Actions the system may propose but must not take alone: model promotion, schema changes,
    data deletion. An administrator approves or rejects; the decision is audit-logged."""

    __tablename__ = "approval_requests"
    id: Mapped[uuid.UUID] = _uuid()
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="pending")
    requested_by: Mapped[str] = mapped_column(String(60), nullable=False)  # a pipeline name or "admin"
    created_at: Mapped[datetime] = _now()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    __table_args__ = (
        CheckConstraint("kind IN ('model_promotion','schema_change','data_deletion','destructive_migration')", name="ck_approval_kind"),
        CheckConstraint("status IN ('pending','approved','rejected')", name="ck_approval_status"),
        {"schema": "ingest"},
    )


# ---------------------------------------------------------------- analytics


class ItemDemandHourly(Base):
    """Demand signals per dish per hour (IST), from events and purchases."""

    __tablename__ = "item_demand_hourly"
    bucket: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    food_item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("food_items.id", ondelete="CASCADE"), primary_key=True)
    cuisine: Mapped[str] = mapped_column(String(40), nullable=False)
    views: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    saves: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shown: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    selected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    purchases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Synthetic history (for the forecasting demo) is stored beside real rows, never mixed with them.
    is_synthetic: Mapped[bool] = mapped_column(primary_key=True, default=False)
    __table_args__ = (Index("ix_demand_cuisine_bucket", "cuisine", "bucket"), {"schema": "analytics"})


class UserSpendDaily(Base):
    __tablename__ = "user_spend_daily"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    category: Mapped[str] = mapped_column(String(30), primary_key=True)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    n: Mapped[int] = mapped_column(Integer, nullable=False)
    __table_args__ = {"schema": "analytics"}


class RecommendationDaily(Base):
    __tablename__ = "recommendation_daily"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    source: Mapped[str] = mapped_column(String(20), primary_key=True)
    model_version: Mapped[str] = mapped_column(String(40), primary_key=True)
    shown: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    clicked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    selected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dismissed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rated_up: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rated_down: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    __table_args__ = {"schema": "analytics"}


class DataQualityResult(Base):
    """One check result from the data quality monitor."""

    __tablename__ = "data_quality_results"
    id: Mapped[uuid.UUID] = _uuid()
    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    checked_at: Mapped[datetime] = _now()
    dataset: Mapped[str] = mapped_column(String(60), nullable=False)
    check: Mapped[str] = mapped_column(String(60), nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False)  # pass | warn | fail
    metric: Mapped[float | None] = mapped_column(Float)
    threshold: Mapped[float | None] = mapped_column(Float)
    details: Mapped[str] = mapped_column(Text, nullable=False, default="")
    remediation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    __table_args__ = (CheckConstraint("status IN ('pass','warn','fail')", name="ck_dq_status"), {"schema": "analytics"})


class Notification(Base):
    """In-app notice for one student (budget alerts, expiring saved deals) or for admins (user_id NULL)."""

    __tablename__ = "notifications"
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    audience: Mapped[str] = mapped_column(String(10), nullable=False, default="student")
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    body: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    dedupe_key: Mapped[str | None] = mapped_column(String(160), unique=True)
    created_at: Mapped[datetime] = _now()
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("audience IN ('student','admin')", name="ck_notification_audience"),
        Index("ix_notifications_user", "user_id", "created_at"),
        {"schema": "analytics"},
    )


# ---------------------------------------------------------------- features


class UserItemInteraction(Base):
    """Implicit-feedback matrix: how one student has interacted with one dish."""

    __tablename__ = "user_item_interactions"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    food_item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("food_items.id", ondelete="CASCADE"), primary_key=True)
    views: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    saves: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shown: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    clicks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    selects: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dismisses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rated_up: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rated_down: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    purchases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_at: Mapped[datetime] = _now()
    __table_args__ = {"schema": "features"}


class UserFeatures(Base):
    __tablename__ = "user_features"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    updated_at: Mapped[datetime] = _now()
    cuisine_affinity: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    flavour_affinity: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    category_affinity: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    price_mean: Mapped[float | None] = mapped_column(Float)
    price_std: Mapped[float | None] = mapped_column(Float)
    n_interactions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    spend_30d: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    active_days_30d: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    __table_args__ = {"schema": "features"}


class ItemFeatures(Base):
    __tablename__ = "item_features"
    food_item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("food_items.id", ondelete="CASCADE"), primary_key=True)
    updated_at: Mapped[datetime] = _now()
    price: Mapped[float] = mapped_column(Float, nullable=False)
    popularity_7d: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    shown_30d: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ctr_30d: Mapped[float | None] = mapped_column(Float)
    select_rate_30d: Mapped[float | None] = mapped_column(Float)
    __table_args__ = {"schema": "features"}


class FeatureStat(Base):
    """Distribution snapshot of one model input, for drift monitoring."""

    __tablename__ = "feature_stats"
    id: Mapped[uuid.UUID] = _uuid()
    feature: Mapped[str] = mapped_column(String(60), nullable=False)
    computed_at: Mapped[datetime] = _now()
    role: Mapped[str] = mapped_column(String(10), nullable=False)  # reference | current
    n: Mapped[int] = mapped_column(Integer, nullable=False)
    missing_rate: Mapped[float] = mapped_column(Float, nullable=False)
    mean: Mapped[float | None] = mapped_column(Float)
    std: Mapped[float | None] = mapped_column(Float)
    histogram: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)  # {"edges": [...], "counts": [...]}
    psi: Mapped[float | None] = mapped_column(Float)
    __table_args__ = (
        CheckConstraint("role IN ('reference','current')", name="ck_feature_stat_role"),
        Index("ix_feature_stats_feature", "feature", "computed_at"),
        {"schema": "features"},
    )

