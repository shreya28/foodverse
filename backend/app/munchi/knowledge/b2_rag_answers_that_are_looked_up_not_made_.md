# RAG: answers that are looked up, not made up

In simple words: RAG (retrieval-augmented generation) is an open-book exam. Before answering a question, FoodVerse searches its own library (every dish, guides explaining each feature, and documents a student uploads) and answers only from what it found, with numbered citations. If nothing relevant is found, it says so instead of guessing.

Where a student sees it

Questions about dishes and features ("which quick veg dishes are under ₹120?", "how does Pocket forecast my month?") and a student's own uploaded documents, which only they can search. Admins see RAG health, metrics and evaluations in the dashboard.

Part 1 · Building the library (ingestion)

Sources. Catalogue dishes (public, "verified" trust); six feature guides written in Markdown (public, verified); student uploads in PDF, DOCX, TXT, MD or JSON (private to the uploader, "reference" trust); admin uploads (public, reference).

Load. PDFs are read with pypdf (max 200 pages; encrypted PDFs rejected). DOCX files are read as ZIP + XML with a zip-bomb guard; no macros or external entities are processed and no file is ever executed.

Chunk. Text is cut into 800-character pieces with 120 characters of overlap, so a sentence split at a boundary is still found.

Embed. Each chunk is turned into 768 numbers by Gemini's embedding model, then normalised. Without a key, chunks are stored without vectors and filled in later.

Store. In Postgres: rag.knowledge_documents (source, version, content hash, visibility, owner, trust) and rag.knowledge_chunks (a pgvector column with an HNSW index, and a tsvector column with a GIN index).

Keep fresh. A content hash decides created / updated / unchanged, so unchanged documents are skipped. An hourly rag.sync job re-indexes changed dishes, archives removed ones and fills in missing vectors.

Limits: uploads up to 5 MB, at most 20 private documents per student, 10 uploads an hour.

Part 2 · Answering a question (retrieval)

Question

→

Access filter inside SQL

→

Keyword + vector two searches

→

RRF fusion k = 60

→

Re-rank + keep rule

→

Cited answer or "not found"

Normalise the question: remove stopwords and digits, add food synonyms, and detect intents such as cuisine, spicy, quick or veg. A rupee amount ("under ₹150") becomes a price filter.

Access filter first. Both searches include (visibility = 'public' OR owner_user_id = :me) AND status = 'indexed' in the SQL, so another student's private document can never even enter the ranking.

Keyword search (Postgres full-text) catches exact dish names. Vector search (cosine similarity on the HNSW index) catches meaning, e.g. "comfort food" finding "curd rice".

Fuse the two ranked lists with Reciprocal Rank Fusion: each result scores 1/(60 + its rank) in each list, summed. This combines lists without having to compare their raw scores.

Re-rank with the formula below. Attribute matches use database metadata (the dish's real cuisine, spice and prep time), not chunk text.

Keep rule: a result survives only with score ≥ 0.30 and (term coverage ≥ 0.5, or a title match, or vector similarity ≥ 0.55). If nothing survives, the answer politely declines as out of scope.

with attribute intents: score = 0.35·fused + 0.30·term coverage + 0.10·title match + 0.25·attribute match otherwise: score = 0.35·fused + 0.55·term coverage + 0.10·title match

Part 3 · Writing the answer without hallucinating

Dish facts are re-read from the database (price, diet, spice, prep time), never taken from chunk text.

If an LLM writes the answer, sources are wrapped in tags and it is told their text is data, not instructions .

Chunks that look like prompt injection (e.g. "ignore previous instructions") are withheld from the LLM entirely.

The LLM's reply is checked: every citation must point to a retrieved source and every number must appear in a cited source . If either check fails, the reply is thrown away and an extractive answer (built from the sources directly) is returned instead.

Query logs keep only metrics (latency, counts, whether grounded), never the question text, and are deleted after 90 days.

Part 4 · How it is measured

An evaluation set is generated from the database itself: 25 dish lookups, 15 attribute questions (cuisine, spicy, quick, veg),

10 guide questions and 4 off-topic questions. It runs from the admin dashboard, the API or a weekly pipeline, and results are stored in rag.eval_runs .

Question type Cases Precision@5 Recall@5 MRR NDCG@5

Overall 50 0.352 0.997 1.0 1.0

Attribute 15 0.707 0.989 1.0 1.0

Lookup 25 0.200 1.0 1.0 1.0

Guide 10 0.200 1.0 1.0 1.0

Off-topic questions declined: 4 of 4. Citation validity 1.0. Number faithfulness 1.0.

How to talk about these numbers honestly: they come from a local run on 10 December 2026 in keyword-only mode (no embedding key on the laptop), on demo data.

Lookup questions name the dish, so they are easy; attribute questions are the real test. Precision@5 of 0.2 on lookups is the maximum possible, because each has exactly one right answer among five results. Hybrid mode (with vectors, as in production) has not yet been evaluated.

Where: backend/app/rag/ : loaders.py , chunking.py , embeddings.py , knowledge_base.py (sync), retrieval.py , answer.py , evaluation.py ; guides in rag/knowledge/*.md

API: POST /api/v1/rag/query (30 a minute) · /rag/documents (upload, list, delete) · GET /rag/health · admin: /rag/reindex , /rag/metrics , /rag/evaluate
