"""Background pipelines: a registry, a runner with retries, and a scheduler tick.

Celery + Redis cannot run on Vercel Functions, where the API is deployed, so pipelines run from:
  * Vercel Cron calling GET /api/v1/internal/cron (authenticated with CRON_SECRET),
  * an administrator pressing "run" / "retry" in the admin dashboard,
  * locally, `python -m app.worker`, which calls the same tick every minute.

Every run is a `pipeline_runs` row with status, attempt, duration, stats and error. A pipeline holds a
Postgres advisory lock while running, so two triggers can never run the same pipeline at once.
"""

from app.tasks.registry import PIPELINES, Pipeline, pipeline
from app.tasks.runner import retry_run, run_pipeline, tick

__all__ = ["PIPELINES", "Pipeline", "pipeline", "retry_run", "run_pipeline", "tick"]
