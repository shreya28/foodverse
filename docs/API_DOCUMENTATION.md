# API documentation (`/api/v1`)

The product APIs (`/api/auth`, `/api/discover`, `/api/pocket`, …) are described in the README. This page covers the intelligence endpoints. FastAPI also serves an OpenAPI schema at `/docs` when the backend runs locally.

## Conventions

- **Auth:** session cookie `fv_session` (HttpOnly JWT). The frontend proxies `/api/*`, so cookies stay same-origin.
- **CSRF:** POST, PUT, PATCH and DELETE must come from an allowed origin (`ALLOWED_ORIGINS`).
- **Errors:** `{"error": {"code", "message", "details"}}`. Admin-only routes return **404**, not 403, to students and to the demo account.
- **Money** is in rupees (₹). **Times** are ISO 8601; the business clock is IST.

```mermaid
flowchart LR
  S[Student] --> A[/agents/] & M[/ml: recommendations, budget/] & R[/rag: query, own documents/] & N[/notifications/]
  AD[Admin] --> AA[/admin: pipelines, quality,<br/>approvals, audit/] & MM[/ml: models, train/] & RR[/rag: reindex, metrics, evaluate/]
  CR[Vercel Cron] --> I[/internal/cron/]
```

## Agents

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/api/v1/agents` | student | Agent registry, permissions and what agents never do |
| POST | `/api/v1/agents/orchestrate` | student | Body `{message (≤ 500), at?}`. Returns 201 with the task: `status`, `planner`, `plan`, `result.{summary, picks, notes, budget, food_dna, experiences, proposed_actions, trace}` |
| GET | `/api/v1/agents/tasks` | student | Own recent tasks |
| GET | `/api/v1/agents/tasks/{id}` | owner | One task |
| POST | `/api/v1/agents/actions/{id}/confirm` | owner | Runs the proposed action (logs the expense). 409 if already closed or expired. |
| POST | `/api/v1/agents/actions/{id}/decline` | owner | Closes the proposal |

## ML

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/api/v1/ml/recommendations?k&max_price&cuisine&open_now` | student | Ranked dishes with `ml_factors` and `model.{version, cold_start}`. `rules-v1` when no model is approved. |
| POST | `/api/v1/ml/recommendations/feedback` | student | `{recommendation_id, action: clicked, dismissed, selected, up or down}` |
| GET | `/api/v1/ml/budget/forecast` | student | `projected_month_total`, `probability_over_budget`, `safe_daily_spend`, `unusual_days`, `explanation[]`, `model` |
| GET | `/api/v1/ml/food-demand/forecast` | student | Hourly demand forecast per cuisine, with intervals (synthetic history) |
| GET | `/api/v1/ml/models` | admin | Registry |
| GET | `/api/v1/ml/models/{id}/metrics` | admin | Test metrics, baselines, cold-start results, data summary |
| POST | `/api/v1/ml/models/{name}/train` | admin | Trains `recommender`, `demand` or `budget`; creates a candidate |

## RAG

| Method | Path | Who | Notes |
|---|---|---|---|
| POST | `/api/v1/rag/query` | student | `{question, k?, category?, cuisine?, max_price?, use_llm?}` → `answer`, `answer_source`, `grounded`, `citations` (S1, S2…), `sources[]`, `facts`, `retrieval`, `withheld_sources`. 30 a minute. |
| GET | `/api/v1/rag/documents?scope=mine\|public\|all` | student (`all`: admin) | List documents |
| POST | `/api/v1/rag/documents` | student | Base64 JSON upload, ≤ 5 MB. Students: private only. |
| GET / DELETE | `/api/v1/rag/documents/{id}` | owner or admin | Owner deletes private documents; admin archives public ones |
| GET | `/api/v1/rag/health` | student | Retrieval mode, chunk and document counts |
| POST | `/api/v1/rag/reindex` | admin | Sync catalogue and guides, fill in missing vectors |
| GET | `/api/v1/rag/metrics` | admin | Last 7 days of query metrics, latest evaluation |
| POST | `/api/v1/rag/evaluate` | admin | Run and store an evaluation |

## Admin and platform

| Method | Path | Notes |
|---|---|---|
| GET | `/api/v1/admin/pipeline-status` | Health of every pipeline, event counts |
| GET | `/api/v1/admin/pipelines/{id}/runs` | Run history |
| POST | `/api/v1/admin/pipelines/{id}/run` · `/retry` | Run now, or retry a failed run |
| GET | `/api/v1/admin/data-quality` | Latest quality report |
| GET | `/api/v1/admin/sources` · POST `/ingest/{source}` | Ingestion sources |
| GET | `/api/v1/admin/quarantine` · POST `/quarantine/{id}/discard` | Quarantined records |
| GET | `/api/v1/admin/schema-changes` · POST `/{id}/decision` | Schema drift decisions |
| GET | `/api/v1/admin/approvals?status` · POST `/{id}/decision` | `{approve, note}`; runs the executor on approval |
| GET | `/api/v1/admin/audit` · `/events/summary` · `/notifications` | Audit log, events, admin alerts |
| POST | `/api/v1/events` | Client events from a signed-in student: FOOD_VIEWED, RECOMMENDATION_CLICKED or RECOMMENDATION_DISMISSED |
| GET | `/api/v1/notifications` · POST `/{id}/read` | A student's own notifications |
| GET | `/api/v1/internal/cron` | Vercel Cron only: `Authorization: Bearer $CRON_SECRET`. 404 when no secret is set. |
