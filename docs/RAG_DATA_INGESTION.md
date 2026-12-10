# RAG data ingestion

```mermaid
flowchart TD
  A[Source] --> B{type}
  B -->|catalogue dish| C[dish_sections<br/>overview, diet, nutrition]
  B -->|guide .md| D[markdown sections]
  B -->|upload| E[loader]
  E --> E1[PDF: pypdf, ≤ 200 pages,<br/>encrypted rejected]
  E --> E2[DOCX: zipfile + XML,<br/>zip-bomb guard]
  E --> E3[TXT / MD / JSON]
  C & D & E1 & E2 & E3 --> H[content hash]
  H --> U{changed?}
  U -->|no| SKIP[unchanged]
  U -->|yes| V[version += 1,<br/>re-chunk, re-embed]
  V --> S[(knowledge_documents<br/>knowledge_chunks)]
```

## Sources

| Source | Visibility | Trust | Metadata kept |
|---|---|---|---|
| Catalogue dishes | public | verified | food_item_id, cuisine, price, diet, spice_level, prep_minutes, demo_data |
| Feature guides (6: about, Crave AI, Food DNA, Pocket, NutriLens, Last Call and Experiences) | public | verified | category |
| Student uploads | private to the uploader | reference | filename, type |
| Admin uploads | public | reference | filename, type |

## Rules

- **Upsert by source key.** The content hash decides between created, updated and unchanged; a change bumps the version.
- **Limits.** Uploads are at most 5 MB, sent as base64 JSON. A student can keep at most 20 private documents.
- **Failures.** A loader error marks the document `failed` with a reason; nothing partial is indexed.
- **Removals.** Dishes removed from the catalogue are archived by `rag.sync`. A student deleting a private document hard-deletes it; an admin deleting a public one archives it.
- **Embeddings.** With no key, chunks are stored without vectors. `reindex_missing_embeddings` fills them in later, so retrieval upgrades from full-text to hybrid without re-ingesting.
