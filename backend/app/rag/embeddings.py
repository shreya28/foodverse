"""Dense embeddings through Google's Gemini embeddings API (optional).

Request/response shapes follow the public `batchEmbedContents` reference:
  POST .../v1beta/models/{model}:batchEmbedContents   header x-goog-api-key
  {"requests": [{"model": "models/{model}", "content": {"parts": [{"text": ...}]},
                 "embedContentConfig": {"outputDimensionality": 768}}]}
  -> {"embeddings": [{"values": [...]}, ...]}
gemini-embedding-2 takes the retrieval task as a text prefix rather than a task-type field, so
documents and queries are prefixed as its guide describes. Vectors are L2-normalised here too.

Without GEMINI_API_KEY (or with RAG_EMBEDDINGS=off) `available()` is False and retrieval falls
back to full-text search. Tests swap in a deterministic embedder with `set_embedder()`.
"""

import logging
from collections.abc import Callable

import httpx
import numpy as np

from app.core.config import get_settings
from app.models.rag import EMBED_DIM

log = logging.getLogger("foodverse.rag")
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents"
BATCH = 50

Embedder = Callable[[list[str], str], list[list[float]]]
_override: Embedder | None = None


def set_embedder(fn: Embedder | None) -> None:
    global _override
    _override = fn


def model_name() -> str:
    return "test-embedder" if _override else get_settings().rag_embedding_model


def available() -> bool:
    s = get_settings()
    return _override is not None or (s.rag_embeddings_enabled and bool(s.gemini_api_key))


def _prefix(text: str, kind: str, title: str = "") -> str:
    if kind == "query":
        return f"task: search result | query: {text}"
    return f"title: {title or 'none'} | text: {text}"


def _gemini(texts: list[str]) -> list[list[float]]:
    s = get_settings()
    model = s.rag_embedding_model
    out: list[list[float]] = []
    with httpx.Client(timeout=s.llm_timeout_seconds) as client:
        for i in range(0, len(texts), BATCH):
            body = {"requests": [{"model": f"models/{model}", "content": {"parts": [{"text": t}]},
                                  "embedContentConfig": {"outputDimensionality": EMBED_DIM}} for t in texts[i:i + BATCH]]}
            r = client.post(URL.format(model=model), json=body, headers={"x-goog-api-key": s.gemini_api_key or ""})
            r.raise_for_status()
            out += [e["values"] for e in r.json()["embeddings"]]
    return out


def embed(texts: list[str], kind: str, titles: list[str] | None = None) -> list[list[float]] | None:
    """Embed texts ("document" or "query"). Returns None (never raises) when unavailable or failing."""
    if not texts or not available():
        return None
    titles = titles or [""] * len(texts)
    prepared = [_prefix(t, kind, ti) for t, ti in zip(texts, titles, strict=True)]
    try:
        vecs = _override(prepared, kind) if _override else _gemini(prepared)
    except Exception as exc:  # network, quota, schema: log the type only, never the key
        log.warning("embedding failed (%s); using full-text retrieval", type(exc).__name__)
        return None
    arr = np.asarray(vecs, dtype=np.float32)
    if arr.ndim != 2 or arr.shape[1] != EMBED_DIM:
        log.warning("embedding returned shape %s; expected (*, %d)", arr.shape, EMBED_DIM)
        return None
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    return (arr / np.where(norms == 0, 1, norms)).tolist()
