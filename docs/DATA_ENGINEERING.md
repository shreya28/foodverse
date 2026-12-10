# Data engineering

Code: `backend/app/data_engineering/`, `backend/app/tasks/`, `backend/app/core/events.py`, `backend/app/core/approvals.py`.

## Pipeline

```mermaid
flowchart LR
  SRC[Catalogue source<br/>demo seed file] --> VAL{validate}
  VAL -->|ok| UP[(food_items, restaurants,<br/>nutrition)]
  VAL -->|bad record| Q[(ingest.quarantined_records)]
  VAL -->|new / changed field| SC[(ingest.schema_observations)]
  SC -->|breaking| DEC[Admin decision]
  UP --> EVT[(events)]
  EVT --> FEAT[features.refresh]
  EVT --> AGG[analytics.aggregate]
  FEAT --> FS[(features.*)]
  AGG --> AN[(analytics.*)]
  FS & AN --> QC[quality.check]
  QC --> DQ[(analytics.data_quality_results)]
  QC -->|failures| NOTE[(analytics.notifications)]
```

## Jobs without Celery

Jobs are rows in `pipeline_runs`. A run is triggered by:

- **Vercel Cron**, which calls `GET /api/v1/internal/cron` with `Authorization: Bearer $CRON_SECRET` and runs whatever is due;
- **an admin**, with Run or Retry in the Intelligence dashboard;
- **a local worker**: `python -m app.worker`.

Each pipeline declares a schedule, a stage and a maximum number of attempts. When retries are exhausted, health becomes `needs_attention` and admins are notified.

| Pipeline | Every | Stage |
|---|---|---|
| `events.process` | 1 min | processing |
| `last_call.expiry` | 5 min | processing |
| `ingest.catalogue` | daily | ingestion |
| `ingest.reprocess_catalogue` | manual | ingestion |
| `analytics.aggregate` | 15 min | processing |
| `features.refresh` | 60 min | processing |
| `quality.check` | 60 min | monitoring |
| `monitor.pipelines` | 10 min | monitoring |
| `monitor.features` | daily | monitoring (PSI drift, missing values) |
| `rag.sync` | 60 min | rag |
| `rag.evaluate`, `ml.train_*` | weekly | rag / ml |
| `maintenance.retention` | daily | monitoring |

## Autonomy with human approval

The monitors act on their own only when the action is safe: retrying a failed run, or flagging an expiring Last Call listing. Anything that changes data or model behaviour waits for an admin decision:

| Decision | Raised by | Where an admin decides |
|---|---|---|
| `model_promotion` approval | ML training | Approvals queue (`/api/v1/admin/approvals`); the executor promotes the candidate and archives the old model |
| Breaking schema change | Ingestion | `POST /api/v1/admin/schema-changes/{id}/decision` |
| Quarantined records | Validation | Discard one (`/quarantine/{id}/discard`) or run `ingest.reprocess_catalogue` after a fix |

Every decision is written to `admin_audit_log`.

## Quality checks

Checks include the oldest unprocessed event age, future-dated expenses, missing nutrition, price outliers (z > 3), duplicate dishes, catalogue freshness, pending schema changes and the quarantine backlog. Each failure carries a remediation hint.

## Retention

`maintenance.retention` deletes processed events, LLM call records, pipeline history, agent tasks (30 days) and RAG query logs (90 days).
