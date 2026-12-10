# RAG retrieval strategy

Code: `backend/app/rag/retrieval.py`.

```mermaid
flowchart LR
  Q[Question] --> N[Normalise:<br/>stopwords, digits removed,<br/>synonyms added]
  N --> I[Detect intents:<br/>cuisine, spicy, quick, veg]
  N --> FT[Full-text OR query<br/>top candidates]
  N --> DE[Dense cosine search<br/>if vectors exist]
  FT & DE --> F[RRF fusion, k = 60]
  F --> R[Rerank]
  I --> R
  R --> K{keep rule}
  K --> OUT[Top results with scores]
```

## Steps

1. **Access filter first.** Both searches include `(visibility = 'public' OR owner_user_id = :uid) AND status = 'indexed'` in SQL, so private documents never reach ranking.
2. **Full-text.** An OR `tsquery` over the question's terms plus food synonyms.
3. **Dense.** A cosine search on the HNSW index, used only when the question and the chunks have vectors.
4. **Fusion.** Reciprocal rank fusion with k = 60.
5. **Rerank.**
   - With attribute intents (cuisine, spicy, quick, veg): `0.35·fused + 0.30·term coverage + 0.10·title match + 0.25·attribute match`. Attribute matches use database metadata, not chunk text.
   - Otherwise: `0.35·fused + 0.55·coverage + 0.10·title`.
6. **Keep rule.** Score ≥ 0.30 **and** (coverage ≥ 0.5, or a title match, or dense similarity ≥ 0.55). If nothing passes, the answer declines as out of scope instead of guessing.

## Budget questions

A ₹ amount in the question ("under ₹150") becomes a `max_price` filter applied to dish facts from the database.

## Modes

`GET /api/v1/rag/health` reports `hybrid` when vectors exist, otherwise `full-text only`. The admin dashboard shows the same.
