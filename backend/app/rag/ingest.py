"""Ingestion: sections -> chunks -> (optional) embeddings -> rag tables, versioned and incremental.

* Same source_key + same content hash  -> skipped (nothing re-embedded).
* Same source_key + different content  -> version + 1, chunks replaced.
* Embedding failures never block indexing: chunks are stored without vectors and remain
  searchable by full text; `reindex` fills vectors in later.
"""

import hashlib
import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.rag import KnowledgeChunk, KnowledgeDocument
from app.rag import embeddings
from app.rag.chunking import chunk_sections
from app.rag.loaders import Section


def content_hash(sections: list[Section], meta: dict) -> str:
    raw = json.dumps([[s.heading, s.text] for s in sections] + [meta], ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def upsert_document(
    db: Session,
    *,
    source_key: str,
    title: str,
    source_type: str,
    sections: list[Section],
    category: str = "general",
    visibility: str = "public",
    owner_user_id: uuid.UUID | None = None,
    trust: str = "reference",
    meta: dict | None = None,
) -> tuple[KnowledgeDocument, str]:
    """Returns (document, outcome) where outcome is created | updated | unchanged."""
    meta = meta or {}
    h = content_hash(sections, meta)
    doc = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.source_key == source_key))
    if doc is not None and doc.content_hash == h and doc.status == "indexed":
        return doc, "unchanged"
    outcome = "created" if doc is None else "updated"
    if doc is None:
        doc = KnowledgeDocument(source_key=source_key, version=1)
        db.add(doc)
    else:
        doc.version += 1
        db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == doc.id))
    doc.title, doc.source_type, doc.category = title[:200], source_type, category
    doc.visibility, doc.owner_user_id, doc.trust = visibility, owner_user_id, trust
    doc.meta, doc.content_hash, doc.error = meta, h, ""
    db.flush()
    chunks = chunk_sections(sections)
    vecs = embeddings.embed([c.content for c in chunks], "document", [c.heading or title for c in chunks])
    model = embeddings.model_name() if vecs else ""
    for i, c in enumerate(chunks):
        db.add(KnowledgeChunk(document_id=doc.id, ord=c.ord, heading=c.heading[:200], content=c.content, tokens=c.tokens,
                              embedding=vecs[i] if vecs else None, embedding_model=model,
                              meta={"document_version": doc.version, **{k: v for k, v in meta.items() if k in ("food_item_id", "cuisine")}}))
    doc.status, doc.indexed_at = "indexed", datetime.now(UTC)
    db.flush()
    return doc, outcome


def reindex_missing_embeddings(db: Session, limit: int = 500) -> dict:
    """Embed chunks stored without vectors (e.g. indexed while no key was configured)."""
    if not embeddings.available():
        return {"embedded": 0, "reason": "no embedding provider configured"}
    rows = list(db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.embedding.is_(None)).limit(limit)))
    vecs = embeddings.embed([r.content for r in rows], "document", [r.heading for r in rows])
    if not vecs:
        return {"embedded": 0, "reason": "embedding call failed"}
    for r, v in zip(rows, vecs, strict=True):
        r.embedding, r.embedding_model = v, embeddings.model_name()
    return {"embedded": len(rows)}
