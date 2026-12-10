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

## How the intelligence features are deployed

1. **Database.** The production build runs `alembic upgrade head`, which applies 0005–0009. Migration 0008 runs `CREATE EXTENSION IF NOT EXISTS vector`; Neon supports pgvector.
2. **No scikit-learn in the API function.** It is training-only, so `backend/pyproject.toml` (what Vercel installs) leaves it out to stay under the function size limit. Inference reads stored NumPy artefacts. On Vercel only the budget model (NumPy-only) can be trained. Train the recommender and demand models from a machine with `requirements.txt` installed, pointed at the production database:

   ```bash
   DATABASE_URL=<production URL, from Vercel> python -m app.worker
   ```

   New candidates then appear in the Intelligence dashboard for approval. The dashboard's Train button for these two returns a message saying so.
3. **Scheduler.** `backend/vercel.json` calls `/api/v1/internal/cron` once a day (21:30 UTC, 03:00 IST), authenticated with `CRON_SECRET`. Each call runs every pipeline that is due, so jobs scheduled more often (events, Last Call expiry, quality checks) catch up daily rather than every few minutes. A more frequent schedule needs a Vercel plan that allows it.
4. **Admin account.** Create it with the CLI against the production database. Never through the API, and never with credentials in the repository:

   ```bash
   ADMIN_EMAIL=… ADMIN_PASSWORD=… DATABASE_URL=<production URL> python -m app.cli create-admin
   ```

5. **Models.** Until an admin approves a promotion, ranking is rules-only and the UI says so.
6. **Embeddings.** Production has `GEMINI_API_KEY`, so `rag.sync` and Re-index add vectors and retrieval becomes hybrid. Run a fresh evaluation after the first re-index.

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
