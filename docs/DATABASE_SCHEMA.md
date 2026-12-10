# Database schema

One Postgres database (Neon in production, Docker `pgvector/pgvector` locally on port 5435), managed by Alembic (`backend/alembic/versions/0001`–`0009`, `include_schemas=True`). The `vector` extension is required from migration 0008 onward.

```mermaid
erDiagram
  users ||--o| student_profiles : has
  users ||--o| food_preferences : "Food DNA"
  users ||--o{ budgets : sets
  users ||--o{ expenses : logs
  users ||--o{ saved_food_items : saves
  users ||--o{ recommendations : receives
  recommendations ||--o{ recommendation_feedback : gets
  restaurants ||--o{ food_items : serves
  restaurants ||--o{ restaurant_schedules : opens
  food_items ||--o| nutrition_information : has
  food_items ||--o{ surplus_listings : "Last Call"
  surplus_listings ||--o{ surplus_reservations : reserved
  experiences ||--o{ experience_bookings : booked
  users ||--o{ conversations : "Crave AI chat"
  conversations ||--o{ conversation_messages : contains
  users ||--o{ AGENT_TASKS : runs
  AGENT_TASKS ||--o{ AGENT_STEPS : "trace"
  AGENT_TASKS ||--o{ AGENT_ACTIONS : proposes
  KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_CHUNKS : "split into"
  users ||--o{ KNOWLEDGE_DOCUMENTS : "owns private"
```

## Schemas and tables

| Schema | Tables | Purpose |
|---|---|---|
| `public` | users, student_profiles, food_preferences, budgets, expenses, restaurants, restaurant_schedules, food_items, nutrition_information, saved_food_items, recommendations, recommendation_feedback, surplus_listings, surplus_reservations, experiences, experience_bookings, payments, conversations, conversation_messages | Product data |
| `public` | events, pipeline_runs, llm_calls, ai_usage, admin_audit_log | Platform: event store, job runs, LLM call records (no prompt text), quotas, audit |
| `ingest` | ingested_records, quarantined_records, schema_observations, approval_requests | Ingestion lineage, bad records, schema drift, human approvals |
| `analytics` | item_demand_hourly, user_spend_daily, recommendation_daily, data_quality_results, notifications | Aggregates, quality results, admin alerts |
| `features` | user_item_interactions, user_features, item_features, feature_stats | ML feature layer and drift statistics |
| `ml` | model_versions | Registry: name, version, status (candidate, production or archived), metrics, NumPy artifact, synthetic flag |
| `rag` | knowledge_documents, knowledge_chunks, query_log, eval_runs | Knowledge base (pgvector `Vector(768)` + HNSW, `tsvector` + GIN), metrics-only query log, evaluations |
| `agents` | tasks, steps, actions | Agent runs, per-agent trace, proposed actions (`log_expense` only) |

## Personal data (DPDP Act, 2023)

- Students' personal data stays in `public` (profile, preferences, expenses). Analytics and features use user ids, never names or emails.
- `rag.query_log` and `llm_calls` do not store question or prompt text.
- Retention: agent tasks 30 days, RAG query logs 90 days; processed events and run history are also pruned (`maintenance.retention`).
- Synthetic demand history in `analytics.item_demand_hourly` is flagged `is_synthetic` and kept apart from real rows. The recommender and budget simulators generate data in memory and store none of it.
