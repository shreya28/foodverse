"""RAG API: grounded question answering over the FoodVerse knowledge base.

Students query public knowledge plus documents they uploaded themselves (private to them).
Administrators manage public documents, re-index and run the evaluation.
"""

import base64
import binascii
import hashlib
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.admin import audit, require_admin
from app.core.database import get_db
from app.core.errors import AppError, not_found
from app.core.security import RateLimiter, current_user
from app.models.rag import KnowledgeChunk, KnowledgeDocument, RagEvalRun, RagQueryLog
from app.rag import embeddings
from app.rag.answer import answer
from app.rag.ingest import upsert_document
from app.rag.loaders import LoaderError, detect_type, load

router = APIRouter(prefix="/api/v1/rag", tags=["rag"])
query_limiter = RateLimiter(limit=30, window_seconds=60)
upload_limiter = RateLimiter(limit=10, window_seconds=3600)
MAX_PRIVATE_DOCS = 20


def _is_admin(user) -> bool:
    return user.role == "admin" and not user.is_demo  # same rule as require_admin


class QueryIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    k: int = Field(5, ge=1, le=10)
    category: Literal["dish", "guide", "general", "personal"] | None = None
    cuisine: str | None = Field(None, max_length=40)
    max_price: float | None = Field(None, ge=10, le=5000)
    use_llm: bool = True


@router.post("/query")
def query(body: QueryIn, db: Session = Depends(get_db), user=Depends(current_user)):
    query_limiter.check(f"rag:{user.id}")
    out = answer(db, body.question, user.id, k=body.k, category=body.category, cuisine=body.cuisine,
                 max_price=body.max_price, use_llm=body.use_llm)
    db.commit()
    return out


def _doc(d: KnowledgeDocument, chunks: int | None = None) -> dict:
    return {"id": str(d.id), "title": d.title, "source_type": d.source_type, "category": d.category, "visibility": d.visibility,
            "trust": d.trust, "version": d.version, "status": d.status, "updated_at": d.updated_at.isoformat(),
            "indexed_at": d.indexed_at.isoformat() if d.indexed_at else None, "chunks": chunks, "mine": None}


@router.get("/documents")
def list_documents(
    scope: Literal["mine", "public", "all"] = "mine",
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    q = select(KnowledgeDocument, func.count(KnowledgeChunk.id)).outerjoin(KnowledgeChunk).group_by(KnowledgeDocument.id)
    if scope == "mine":
        q = q.where(KnowledgeDocument.owner_user_id == user.id)
    elif scope == "public":
        q = q.where(KnowledgeDocument.visibility == "public")
    elif not _is_admin(user):
        raise AppError(404, "not_found", "Not found.")
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.execute(q.order_by(KnowledgeDocument.updated_at.desc()).offset((page - 1) * size).limit(size)).all()
    items = []
    for d, n in rows:
        it = _doc(d, n)
        it["mine"] = d.owner_user_id == user.id
        items.append(it)
    return {"items": items, "page": page, "size": size, "total": total}


class UploadIn(BaseModel):
    filename: str = Field(min_length=3, max_length=200)
    content_base64: str = Field(max_length=7_000_000)
    title: str | None = Field(None, max_length=200)
    visibility: Literal["private", "public"] = "private"
    category: Literal["general", "personal", "guide", "nutrition", "policy"] = "personal"


@router.post("/documents", status_code=201)
def upload(body: UploadIn, db: Session = Depends(get_db), user=Depends(current_user)):
    """Students may upload PRIVATE documents (only they can retrieve them). Public documents are admin-only."""
    admin = _is_admin(user)
    if body.visibility == "public" and not admin:
        raise AppError(403, "forbidden", "Only administrators can add public knowledge.")
    upload_limiter.check(f"upload:{user.id}")
    if not admin:
        owned = db.scalar(select(func.count()).select_from(KnowledgeDocument)
                          .where(KnowledgeDocument.owner_user_id == user.id, KnowledgeDocument.status != "archived"))
        if owned >= MAX_PRIVATE_DOCS:
            raise AppError(409, "limit_reached", f"You can keep up to {MAX_PRIVATE_DOCS} private documents.")
    try:
        data = base64.b64decode(body.content_base64, validate=True)
        kind = detect_type(body.filename)
        sections = load(data, kind)
    except (binascii.Error, ValueError) as exc:
        msg = str(exc) if isinstance(exc, LoaderError) else "File content must be base64."
        raise AppError(422, "invalid_document", msg) from exc
    digest = hashlib.sha256(data).hexdigest()
    owner = None if body.visibility == "public" else user.id
    key = f"upload:{owner or 'public'}:{body.filename.lower()}"
    doc, outcome = upsert_document(
        db, source_key=key, title=body.title or body.filename, source_type=kind, sections=sections,
        category="guide" if body.visibility == "public" and body.category == "personal" else body.category,
        visibility=body.visibility, owner_user_id=owner, meta={"filename": body.filename, "sha256": digest, "bytes": len(data)},
    )
    if admin and body.visibility == "public":
        audit(db, user.id, "rag.document.upsert", str(doc.id), outcome=outcome)
    db.commit()
    n = db.scalar(select(func.count()).select_from(KnowledgeChunk).where(KnowledgeChunk.document_id == doc.id))
    return {**_doc(doc, n), "mine": owner == user.id, "outcome": outcome, "embedded": bool(embeddings.available())}


@router.get("/documents/{doc_id}")
def get_document(doc_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(current_user)):
    d = db.get(KnowledgeDocument, doc_id)
    if d is None or (d.visibility == "private" and d.owner_user_id != user.id):
        raise not_found("Document")
    chunks = list(db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.document_id == d.id).order_by(KnowledgeChunk.ord)))
    return {**_doc(d, len(chunks)), "mine": d.owner_user_id == user.id,
            "chunks": [{"ord": c.ord, "heading": c.heading, "content": c.content, "tokens": c.tokens, "embedded": c.embedding is not None}
                       for c in chunks]}


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: uuid.UUID, db: Session = Depends(get_db), user=Depends(current_user)):
    """A student can delete their own private documents outright. Public documents are archived
    (no longer retrievable, kept for audit); permanent deletion of public data needs an approval."""
    d = db.get(KnowledgeDocument, doc_id)
    if d is None or (d.visibility == "private" and d.owner_user_id != user.id):
        raise not_found("Document")
    if d.visibility == "private":
        db.delete(d)
        db.commit()
        return {"deleted": str(doc_id)}
    if not _is_admin(user):
        raise not_found("Document")
    d.status = "archived"
    audit(db, user.id, "rag.document.archive", str(d.id))
    db.commit()
    return {"archived": str(doc_id)}


@router.post("/reindex")
def reindex(db: Session = Depends(get_db), admin=Depends(require_admin)):
    from app.tasks.runner import run_pipeline

    audit(db, admin.id, "rag.reindex", "knowledge_base")
    db.commit()
    return run_pipeline("rag.sync", "admin")


@router.get("/health")
def health(db: Session = Depends(get_db), _=Depends(current_user)):
    from app.rag.knowledge_base import counts

    c = counts(db)
    return {"status": "ok" if c["chunks"] else "empty", "retrieval_mode": "hybrid" if embeddings.available() else "text_only",
            "embedding_model": embeddings.model_name() if embeddings.available() else None, **c}


@router.get("/metrics")
def metrics(db: Session = Depends(get_db), _=Depends(require_admin)):
    from datetime import UTC, datetime, timedelta

    since = datetime.now(UTC) - timedelta(days=7)
    row = db.execute(select(func.count(), func.avg(RagQueryLog.latency_ms),
                            func.percentile_cont(0.95).within_group(RagQueryLog.latency_ms),
                            func.avg(case((RagQueryLog.grounded, 1), else_=0))
                            ).where(RagQueryLog.at >= since)).one()
    by_source = dict(db.execute(select(RagQueryLog.answer_source, func.count()).where(RagQueryLog.at >= since)
                                .group_by(RagQueryLog.answer_source)).all())
    last = db.scalar(select(RagEvalRun).order_by(RagEvalRun.at.desc()).limit(1))
    return {
        "last_7_days": {"queries": row[0], "avg_latency_ms": round(row[1] or 0), "p95_latency_ms": round(row[2] or 0),
                        "grounded_rate": round(float(row[3]), 3) if row[3] is not None else None, "answer_source": by_source},
        "latest_evaluation": None if last is None else {"id": str(last.id), "at": last.at.isoformat(), "mode": last.mode,
                                                         "cases": last.cases, "metrics": last.metrics},
    }


@router.post("/evaluate")
def evaluate(with_answers: bool = True, db: Session = Depends(get_db), admin=Depends(require_admin)):
    from app.rag.evaluation import run

    out = run(db, admin.id, with_answers=with_answers)
    audit(db, admin.id, "rag.evaluate", out["id"])
    db.commit()
    return out
