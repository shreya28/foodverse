# RAG security

```mermaid
flowchart TD
  U[Signed-in user] --> AUTH{session valid?}
  AUTH -->|no| X401[401]
  AUTH -->|yes| ACL[SQL filter:<br/>public OR own, indexed only]
  ACL --> RET[Retrieval]
  RET --> INJ{chunk looks like<br/>instructions?}
  INJ -->|yes| WH[withheld from the prompt]
  INJ -->|no| CTX[context]
  CTX --> GEN[Answer]
  GEN --> CHK{citations valid and<br/>numbers grounded?}
  CHK -->|no| EXT[extractive fallback]
  CHK -->|yes| OUT[answer]
```

| Risk | Control |
|---|---|
| Reading another student's documents | Access control is in the SQL of every search, not applied after ranking. Private documents are visible only to their owner. Listing all documents is admin only. |
| Students publishing content | Students can upload private documents only; a public upload returns 403. Public knowledge is admin-managed. |
| Prompt injection inside documents | Chunks that look like instructions (for example "ignore previous instructions") are withheld from the LLM context. Uploads are labelled `reference` trust, never `verified`. |
| Hallucinated facts | Dish facts are re-read from the database. LLM answers must cite retrieved chunks, and every number must appear in a cited source; otherwise the answer is replaced by an extractive one. |
| Malicious files | 5 MB limit; PDFs capped at 200 pages, encrypted PDFs rejected; DOCX parsed with a zip-bomb guard; no macros or external entities are processed. No file is executed. |
| Abuse and cost | Per-user rate limits: 30 queries a minute and 10 uploads an hour; at most 20 private documents; the AI daily quota for LLM wording. Sources are wrapped in tags and the prompt says their text is data, not instructions. |
| Personal data | Query logs keep metrics only, never the question text, and are deleted after 90 days. Embedding calls send chunk text only, never user identifiers. |
| Admin surface | Admin endpoints return 404 to non-admins and to the demo account. Every admin action is written to `admin_audit_log`. |
| Secrets | The Gemini key is read from the environment only and never logged. |
