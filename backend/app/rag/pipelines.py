"""Keep the knowledge base in step with the catalogue and guides (incremental: unchanged
documents are skipped), and fill in embeddings for chunks indexed while no key was set."""

from sqlalchemy.orm import Session

from app.tasks.registry import pipeline


@pipeline("rag.sync", "Re-index changed catalogue dishes and guides; embed chunks missing vectors", every_minutes=60, stage="rag")
def sync(db: Session) -> dict:
    from app.rag.ingest import reindex_missing_embeddings
    from app.rag.knowledge_base import sync_all

    out = sync_all(db)
    out["embeddings"] = reindex_missing_embeddings(db)
    return out


@pipeline("rag.evaluate", "Run the retrieval/answer evaluation set and store the result", every_minutes=7 * 24 * 60, max_attempts=1, stage="rag")
def evaluate(db: Session) -> dict:
    import uuid

    from app.rag.evaluation import run

    out = run(db, uuid.UUID(int=0), with_answers=True)  # an anonymous principal: public knowledge only
    return {"id": out["id"], "overall": out["retrieval"]["overall"], "mode": out["mode"]}
