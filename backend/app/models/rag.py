"""Knowledge base for retrieval-augmented generation (schema `rag`).

Documents are versioned: re-ingesting changed content bumps `version` and replaces its chunks;
unchanged content (same hash) is skipped. Chunks carry a dense embedding (nullable: when no
embedding provider is configured, retrieval uses full-text search only) and a stored tsvector.

Access control lives on the document: `visibility = 'public'` is readable by every signed-in
student; `'private'` only by `owner_user_id`. Retrieval filters on this in SQL, before ranking.
"""

import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, Computed, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

EMBED_DIM = 768


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Stable identity of the source, e.g. "catalogue:food_item:<uuid>" or "upload:<sha>".
    source_key: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    source_type: Mapped[str] = mapped_column(String(12), nullable=False)  # pdf docx txt md json db
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False, default="general")  # dish, guide, policy, nutrition...
    visibility: Mapped[str] = mapped_column(String(10), nullable=False, default="public")
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="indexed")  # indexed | failed | archived
    # Trust level of the content: "verified" facts (from the database) vs "reference" text.
    trust: Mapped[str] = mapped_column(String(10), nullable=False, default="reference")
    meta: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)
    error: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    chunks: Mapped[list["KnowledgeChunk"]] = relationship(back_populates="document", cascade="all, delete-orphan", passive_deletes=True)
    __table_args__ = (
        CheckConstraint("visibility IN ('public','private')", name="ck_kd_visibility"),
        CheckConstraint("visibility = 'public' OR owner_user_id IS NOT NULL", name="ck_kd_private_owner"),
        CheckConstraint("status IN ('indexed','failed','archived')", name="ck_kd_status"),
        CheckConstraint("trust IN ('verified','reference')", name="ck_kd_trust"),
        Index("ix_kd_visibility_owner", "visibility", "owner_user_id"),
        {"schema": "rag"},
    )


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rag.knowledge_documents.id", ondelete="CASCADE"), nullable=False)
    ord: Mapped[int] = mapped_column(Integer, nullable=False)
    heading: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding = mapped_column(Vector(EMBED_DIM), nullable=True)
    embedding_model: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    search = mapped_column(TSVECTOR, Computed("to_tsvector('english', coalesce(heading, '') || ' ' || content)", persisted=True))
    meta: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)
    document: Mapped[KnowledgeDocument] = relationship(back_populates="chunks")
    __table_args__ = (
        Index("ix_kc_document", "document_id", "ord"),
        Index("ix_kc_search", "search", postgresql_using="gin"),
        Index("ix_kc_embedding", "embedding", postgresql_using="hnsw", postgresql_ops={"embedding": "vector_cosine_ops"}),
        {"schema": "rag"},
    )


class RagQueryLog(Base):
    """Observability: what was retrieved and how long it took. Stores no query text (it may be personal)."""

    __tablename__ = "query_log"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(12), nullable=False)  # hybrid | text_only
    candidates: Mapped[int] = mapped_column(Integer, nullable=False)
    returned: Mapped[int] = mapped_column(Integer, nullable=False)
    top_score: Mapped[float | None] = mapped_column()
    grounded: Mapped[bool] = mapped_column(nullable=False)
    answer_source: Mapped[str] = mapped_column(String(12), nullable=False)  # llm | extractive | none
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    __table_args__ = ({"schema": "rag"},)


class RagEvalRun(Base):
    """One run of the retrieval/answer evaluation set (labels derived from the database)."""

    __tablename__ = "eval_runs"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    mode: Mapped[str] = mapped_column(String(12), nullable=False)
    cases: Mapped[int] = mapped_column(Integer, nullable=False)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    __table_args__ = ({"schema": "rag"},)
