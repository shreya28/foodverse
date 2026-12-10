# Deployment

FoodVerse runs as two Vercel projects from this repository, with a Neon Postgres database. Setup details for the existing product (projects, Neon connection, base settings) are in the README's "Deployment" section. This page covers what the intelligence features add.

```mermaid
flowchart LR
  GH[Push to main] --> B1[Build foodverse<br/>Next.js]
  GH --> B2[Build foodverse-api<br/>FastAPI]
  B2 --> DB1[deploy_build:<br/>alembic upgrade head + seed]
  DB1 --> NEON[(Neon Postgres<br/>+ vector extension)]
  CRON[Vercel Cron] -->|Bearer CRON_SECRET| IC[/api/v1/internal/cron/]
  IC --> RUN[run due pipelines]
  RUN --> NEON
  ADM[Admin via CLI] --> NEON
```

## Status

The intelligence features (migrations 0005–0009, agents, ML, RAG and the admin dashboard) are **built and tested locally but not deployed yet**. These steps are still to do:

1. **Database.** The production build runs `alembic upgrade head`, which applies 0005–0009. Migration 0008 runs `CREATE EXTENSION IF NOT EXISTS vector`; Neon supports pgvector.
2. **Bundle size.** scikit-learn and SciPy add roughly 240 MB installed. Check the API function against Vercel's Python function size limit before deploying. If it doesn't fit, move training out of the web function (run `python -m app.worker` or the `ml.train_*` pipelines from a separate machine) and keep NumPy-only inference in the API. Inference doesn't import scikit-learn.
3. **Scheduler.** Add a cron entry for `/api/v1/internal/cron` to the API project and set `CRON_SECRET` as a sensitive variable. The endpoint runs every pipeline that is due, so a less frequent cron still catches up, only later. Cron frequency limits depend on the Vercel plan; check them before relying on minute-level jobs.
4. **Admin account.** Create it with the CLI against the production database. Never through the API, and never with credentials in the repository:

   ```bash
   ADMIN_EMAIL=… ADMIN_PASSWORD=… python -m app.cli create-admin
   ```

5. **Models.** Run the training pipelines once, review the metrics in the Intelligence dashboard and approve the promotions you accept. Until then, ranking is rules-only.
6. **Optional AI.**
   - `GEMINI_API_KEY` with `RAG_EMBEDDINGS_ENABLED=true` turns on hybrid retrieval; then run Re-index and a fresh evaluation.
   - Without it, everything works on full-text search and templates.

## Settings added by the intelligence features

| Variable | Default | Purpose |
|---|---|---|
| `CRON_SECRET` | unset (cron disabled) | Shared secret for Vercel Cron |
| `ML_RANKING_ENABLED` | true | Blend an approved recommender into ranking |
| `RAG_EMBEDDINGS_ENABLED` | true | Use Gemini embeddings when a key exists (no key: full-text only) |
| `RAG_EMBEDDING_MODEL` | `gemini-embedding-2` | Embedding model |
| `LLM_PROVIDER`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `LLM_API_KEY` | unset | Optional wording and planning; never a source of facts |
| `AI_DAILY_LIMIT`, `AI_VISITOR_DAILY_LIMIT` | 200 site-wide, 15 per visitor | Daily LLM quota |

All secrets go in Vercel environment variables (sensitive) or a local `.env`, which is git-ignored. None are committed.

## Rollback

- **Code:** promote the previous Vercel deployment.
- **Models:** there is no one-click model rollback yet. Set `ML_RANKING_ENABLED=false` to rank with rules only, then train and approve a replacement.
- **Schema:** 0005–0009 only add schemas, tables, indexes and the `users.role` column, so older code keeps working with the newer database.
