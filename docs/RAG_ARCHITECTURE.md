# RAG architecture

FoodVerse answers questions about dishes and its own features from a permission-filtered knowledge base. Code: `backend/app/rag/`. Endpoint: `POST /api/v1/rag/query`.

```mermaid
flowchart LR
  subgraph Ingest
    CAT[(Catalogue dishes)] --> KB[knowledge_base.sync_catalogue]
    GUIDES[Feature guides<br/>app/rag/knowledge/*.md] --> KB2[sync_guides]
    UP[Student uploads<br/>pdf, docx, txt, md, json] --> LD[loaders]
    KB & KB2 & LD --> CH[chunking<br/>800 chars, 120 overlap]
    CH --> EMB{embeddings available?}
    EMB -->|yes| VEC[Gemini vectors<br/>768-d]
    EMB -->|no| NOV[no vector]
    VEC & NOV --> STORE[(rag.knowledge_chunks<br/>vector + tsvector)]
  end
  subgraph Query
    Q[Question] --> ACL[Access filter in SQL]
    ACL --> FT[Full-text search]
    ACL --> DS[Dense search]
    FT & DS --> RRF[Reciprocal rank fusion k=60]
    RRF --> RR[Rerank: coverage, title, attributes]
    RR --> GATE{relevant enough?}
    GATE -->|no| ABS[Decline: out of scope]
    GATE -->|yes| ANS[Grounded answer + citations]
  end
  STORE --> ACL
```

## Components

| Part | Detail |
|---|---|
| Storage | `rag.knowledge_documents` (source key, version, content hash, visibility, owner, trust) and `rag.knowledge_chunks` (pgvector `Vector(768)` with HNSW cosine index, `tsvector` with GIN index) |
| Embeddings | Gemini `gemini-embedding-2` via `batchEmbedContents`, 768 dimensions, L2-normalised. Optional: `RAG_EMBEDDINGS_ENABLED` plus a Gemini key. |
| Retrieval | See [RAG_RETRIEVAL_STRATEGY.md](RAG_RETRIEVAL_STRATEGY.md) |
| Answers | Built from cited chunks. Dish facts (price, diet, spice, prep time) are **re-read from the database**, not from chunk text. An LLM may write the answer only if every citation is valid and every number appears in a cited source; otherwise an extractive answer is returned. |
| Logging | `rag.query_log` stores latency, result counts and grounding, **not the question text**. Deleted after 90 days. |
| Freshness | `rag.sync` runs hourly: changed dishes are re-indexed, removed ones archived, missing vectors filled in. |

Related: [RAG_DATA_INGESTION.md](RAG_DATA_INGESTION.md), [RAG_EVALUATION.md](RAG_EVALUATION.md), [RAG_SECURITY.md](RAG_SECURITY.md).
