# RAG evaluation

Code: `backend/app/rag/evaluation.py`. Run it from the admin dashboard (Knowledge base → Run evaluation), with `POST /api/v1/rag/evaluate`, or through the weekly `rag.evaluate` pipeline. Results are stored in `rag.eval_runs`.

```mermaid
flowchart LR
  DB[(Catalogue + guides)] --> C[Build cases]
  C --> L[25 dish lookups]
  C --> A[Attribute questions<br/>cuisine / spicy / quick / veg]
  C --> G[10 guide questions]
  C --> O[4 out-of-scope]
  L & A & G & O --> RUN[Retrieve + answer<br/>as an anonymous user]
  RUN --> M[Metrics]
  M --> S[(rag.eval_runs)]
```

## Metrics

- **Retrieval:** Precision@5, Recall@5, MRR, NDCG@5, by question type.
- **Abstention:** whether out-of-scope questions are declined.
- **Citation validity:** every cited id was actually retrieved.
- **Number faithfulness:** every number in an answer appears in a cited chunk or in database facts for a cited dish.

## Latest result (dev database, 10 December 2026, full-text only: no embedding key locally)

| Question type | Cases | P@5 | R@5 | MRR | NDCG@5 |
|---|---|---|---|---|---|
| Overall | 50 | 0.352 | 0.997 | 1.0 | 1.0 |
| Attribute | 15 | 0.707 | 0.989 | 1.0 | 1.0 |
| Lookup | 25 | 0.200 | 1.0 | 1.0 | 1.0 |
| Guide | 10 | 0.200 | 1.0 | 1.0 | 1.0 |

Off-topic questions declined: 4 of 4. Citation validity 1.0. Number faithfulness 1.0.

## Caveats

- **The labels come from the demo catalogue and FoodVerse's own guides.** This measures retrieval over demo data, not real-world quality.
- **Lookup questions contain the dish name, so they are easy.** The perfect MRR and NDCG mostly reflect that. Attribute questions are the more informative test.
- **Low P@5 on lookups and guides is expected:** each has one relevant document, so five results can contain at most one hit (maximum 0.2).
- **Hybrid mode has not been evaluated.** It needs a Gemini key. Run the evaluation again after adding one.
