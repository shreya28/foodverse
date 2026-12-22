"""Hybrid retrieval: dense (pgvector cosine) + full-text (tsvector) + metadata filters,
fused with Reciprocal Rank Fusion, then reranked and thresholded.

Access control is applied INSIDE both SQL queries (public documents, or private documents the
requesting student owns), so another student's private material can never enter the candidates.

Rerank score (0..1) = 0.35 * fused rank score + 0.30 * query-term coverage + 0.10 * title coverage
                   + 0.25 * attribute match
Attribute match uses document metadata for intents detected in the query (a cuisine, "spicy",
"quick", "veg"): the share of those intents a dish satisfies. Without such intents its weight
moves to term coverage. A chunk is kept only if it scores >= MIN_SCORE and matches at least half
of the query terms, or its title matches, or its dense similarity is strong on its own. If
nothing survives, the caller answers "not in the knowledge base".
"""

import re
import time
import uuid
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.rag import embeddings

RRF_K = 60
CANDIDATES = 30
MIN_SCORE = 0.30
MIN_DENSE_ALONE = 0.55
_STOP = set("a an and are as at be by can do for from have i in is it me my of on or so some something that the this to want what "
            "which with would you your please prefer preferably left today help suggest give tell about know how much who what "
            "when where why does did get need like find show explain understand its value under below food dish dishes".split())
_SYNONYMS = {"cheap": ["affordable", "budget"], "affordable": ["cheap", "budget"], "quick": ["fast", "minutes", "ready"],
             "healthy": ["nutrition", "protein", "calories"], "nutritional": ["nutrition", "calories", "protein"],
             "spicy": ["spice", "hot"], "veg": ["vegetarian"], "vegetarian": ["veg"]}


@dataclass
class Hit:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    title: str
    heading: str
    content: str
    category: str
    trust: str
    meta: dict
    dense: float | None = None
    text_rank: float | None = None
    fused: float = 0.0
    score: float = 0.0
    signals: dict = field(default_factory=dict)


def terms(query: str) -> list[str]:
    # Bare numbers are left to the price filter; they say little about relevance.
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in _STOP and len(w) > 1 and not w.isdigit()]
    seen, out = set(), []
    for w in words:
        if w not in seen:
            seen.add(w)
            out.append(w)
    return out


def _tsquery(ts: list[str]) -> str:
    expanded = list(dict.fromkeys(ts + [s for t in ts for s in _SYNONYMS.get(t, [])]))
    return " | ".join(expanded)


_ACCESS = "(d.visibility = 'public' OR d.owner_user_id = :uid) AND d.status = 'indexed'"


def _filters(category: str | None, cuisine: str | None, max_price: float | None) -> tuple[str, dict]:
    sql, params = "", {}
    if category:
        sql += " AND d.category = :category"
        params["category"] = category
    else:
        # Munchi's documents about the website itself are only searched when asked for by name.
        sql += " AND d.category <> 'site'"
    if cuisine:
        sql += " AND d.metadata->>'cuisine' = :cuisine"
        params["cuisine"] = cuisine
    if max_price is not None:
        sql += " AND (d.metadata->>'price' IS NULL OR (d.metadata->>'price')::float <= :max_price)"
        params["max_price"] = max_price
    return sql, params


_COLS = "c.id, c.document_id, d.title, c.heading, c.content, d.category, d.trust, d.metadata AS meta"


def search(db: Session, query: str, user_id: uuid.UUID, *, k: int = 5, category: str | None = None,
           cuisine: str | None = None, max_price: float | None = None) -> tuple[list[Hit], dict]:
    started = time.perf_counter()
    ts = terms(query)
    fsql, fparams = _filters(category, cuisine, max_price)
    base = {"uid": user_id, "n": CANDIDATES, **fparams}
    hits: dict[uuid.UUID, Hit] = {}

    text_rows = []
    if ts:
        text_rows = db.execute(text(f"""
            SELECT {_COLS}, ts_rank_cd(c.search, q) AS r
            FROM rag.knowledge_chunks c JOIN rag.knowledge_documents d ON d.id = c.document_id,
                 to_tsquery('english', :tsq) q
            WHERE c.search @@ q AND {_ACCESS}{fsql}
            ORDER BY r DESC LIMIT :n"""), {**base, "tsq": _tsquery(ts)}).all()
    for rank, r in enumerate(text_rows):
        h = hits.setdefault(r.id, Hit(r.id, r.document_id, r.title, r.heading, r.content, r.category, r.trust, r.meta))
        h.text_rank = float(r.r)
        h.fused += 1 / (RRF_K + rank + 1)

    mode = "text_only"
    qvec = embeddings.embed([query], "query") if embeddings.available() else None
    if qvec:
        mode = "hybrid"
        dense_rows = db.execute(text(f"""
            SELECT {_COLS}, 1 - (c.embedding <=> CAST(:q AS vector)) AS sim
            FROM rag.knowledge_chunks c JOIN rag.knowledge_documents d ON d.id = c.document_id
            WHERE c.embedding IS NOT NULL AND {_ACCESS}{fsql}
            ORDER BY c.embedding <=> CAST(:q AS vector) LIMIT :n"""), {**base, "q": str(qvec[0])}).all()
        for rank, r in enumerate(dense_rows):
            h = hits.setdefault(r.id, Hit(r.id, r.document_id, r.title, r.heading, r.content, r.category, r.trust, r.meta))
            h.dense = float(r.sim)
            h.fused += 1 / (RRF_K + rank + 1)

    wanted = intents(query)
    ranked = rerank(list(hits.values()), ts, two_lists=bool(qvec), wanted=wanted)
    kept = [h for h in ranked if h.score >= MIN_SCORE
            and (h.signals["coverage"] >= 0.5 or h.signals["title_coverage"] > 0 or (h.dense or 0) >= MIN_DENSE_ALONE)]
    # One chunk per document in the top k keeps sources diverse.
    out, seen = [], set()
    for h in kept:
        if h.document_id in seen:
            continue
        seen.add(h.document_id)
        out.append(h)
        if len(out) == k:
            break
    info = {"mode": mode, "candidates": len(hits), "query_terms": ts, "intents": wanted, "latency_ms": int((time.perf_counter() - started) * 1000)}
    return out, info


def intents(query: str) -> dict:
    from app.data_engineering.contracts import CUISINES

    q = " " + re.sub(r"[^a-z0-9 ]+", " ", query.lower()) + " "
    out: dict = {}
    cuisines = [c for c in CUISINES if f" {c.replace('_', ' ')} " in q]
    if cuisines:
        out["cuisine"] = cuisines
    if re.search(r" (spicy|hot|spice) ", q):
        out["spicy"] = True
    if re.search(r" (quick|fast|hurry|class in|minutes|short on time) ", q):
        out["quick"] = True
    if re.search(r" (veg|vegetarian) ", q) and " non veg " not in q:
        out["veg"] = True
    return out


def attribute_match(meta: dict, wanted: dict) -> float | None:
    if not wanted or "cuisine" not in meta:  # only dish documents carry attributes
        return None
    checks = []
    if "cuisine" in wanted:
        checks.append(meta.get("cuisine") in wanted["cuisine"])
    if wanted.get("spicy"):
        checks.append((meta.get("spice_level") or 0) >= 3)
    if wanted.get("quick"):
        checks.append((meta.get("prep_minutes") or 99) <= 15)
    if wanted.get("veg"):
        checks.append(meta.get("diet") == "veg")
    return sum(checks) / len(checks)


def rerank(hits: list[Hit], ts: list[str], two_lists: bool, wanted: dict | None = None) -> list[Hit]:
    best = 2 / (RRF_K + 1) if two_lists else 1 / (RRF_K + 1)
    for h in hits:
        body = (h.heading + " " + h.content).lower()
        title = h.title.lower()
        cov = sum(1 for t in ts if re.search(rf"\b{re.escape(t)}", body)) / len(ts) if ts else 0.0
        tcov = sum(1 for t in ts if t in title) / len(ts) if ts else 0.0
        fused = min(1.0, h.fused / best)
        attr = attribute_match(h.meta, wanted or {})
        if attr is None:
            h.score = round(0.35 * fused + 0.55 * cov + 0.10 * tcov, 4)
        else:
            h.score = round(0.35 * fused + 0.30 * cov + 0.10 * tcov + 0.25 * attr, 4)
        h.signals = {"fused": round(fused, 3), "coverage": round(cov, 3), "title_coverage": round(tcov, 3),
                     "attributes": None if attr is None else round(attr, 3), "dense": None if h.dense is None else round(h.dense, 3)}
    return sorted(hits, key=lambda h: -h.score)
