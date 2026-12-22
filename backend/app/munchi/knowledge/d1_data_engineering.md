# Data engineering

In simple words: every meaningful change (a saved dish, an expense, a recommendation shown or rated) automatically becomes an event . Background jobs turn events into features for ML and numbers for dashboards, and keep checking that the data is healthy.

All of it runs inside Postgres.

Ingest catalogue, validated

→

Quarantine bad records held back

→

Events change-data capture

→

Features & analytics refreshed by jobs

→

Quality checks alerts with fixes

Change-data capture and the event bus

One SQLAlchemy before_flush hook watches every save. When a student saves a dish, logs an expense, is shown or rates a recommendation, reserves

Last Call food or books an experience, the hook emits an event in the same database transaction . If the change rolls back, the event never existed; no endpoint can forget to emit one. Each event type has a versioned Pydantic contract, and payloads carry only ids and numbers (no names, emails or free text).

A processor runs handlers later, with per-event savepoints, retries and quarantine.

Ingestion

The catalogue is ingested from a source file and validated record by record. Bad records go to ingest.quarantined_records with a reason instead of breaking the load. New or changed fields are recorded as schema observations; a breaking schema change waits for an admin's decision.

Scheduled pipelines (jobs without Celery)

Jobs are rows in pipeline_runs . Each pipeline declares a schedule, a stage and a maximum number of attempts. A Postgres advisory lock stops two copies of the same pipeline running at once. Runs are triggered by Vercel Cron (an authenticated call to /api/v1/internal/cron that runs whatever is due), by an admin, or by a local worker ( python -m app.worker ).

Pipeline Every What it does events.process 1 min Runs event handlers last_call.expiry 5 min Expires listings, notifies students who saved the dish ingest.catalogue / reprocess_catalogue daily / manual Loads and validates the catalogue; reprocesses quarantine after a fix analytics.aggregate 15 min Hourly demand, daily spend, daily recommendation stats features.refresh 60 min Rebuilds ML features and interactions quality.check 60 min Data-quality checks (below)

monitor.pipelines / monitor.features 10 min / daily Failed-run alerts; feature drift (PSI) and missing values rag.sync / rag.evaluate 60 min / weekly Keeps the knowledge base fresh; runs the RAG evaluation ml.train_* (3) weekly Trains the three models and files approvals maintenance.retention daily Deletes old events, LLM call records, run history, agent tasks (30 days), RAG query logs (90 days)

On Vercel's free plan the cron runs once a day (03:00 IST), so jobs scheduled more often catch up once daily. A paid plan allows more frequent runs.

Quality checks and human approval

Checks include the age of the oldest unprocessed event, future-dated expenses, missing nutrition, price outliers (z-score above 3), duplicate dishes, catalogue freshness, pending schema changes and the quarantine backlog. Each failure carries a remediation hint and notifies admins. Monitors act alone only when it is safe (retrying a failed run); anything that changes data or model behaviour (model promotion, breaking schema changes, reprocessing quarantine) waits for an admin, and every decision is audit-logged.

Where: backend/app/events/ ( capture.py , bus.py , schemas.py ) · backend/app/data_engineering/ (ingestion, quality, monitoring, pipelines) · backend/app/tasks/ · core/approvals.py
