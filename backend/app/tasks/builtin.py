"""Built-in pipelines. Data engineering, ML and RAG modules register theirs in their own files,
which are imported at the bottom of this module."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.events.bus import process_pending
from app.tasks.registry import pipeline

# Retention (DPDP Act: keep personal data only as long as it is needed).
EVENT_RETENTION_DAYS = 180
LLM_CALL_RETENTION_DAYS = 30
RUN_RETENTION_DAYS = 60
AGENT_TASK_RETENTION_DAYS = 30
RAG_LOG_RETENTION_DAYS = 90


@pipeline("events.process", "Run handlers for new events (features, aggregates, alerts)", every_minutes=1, stage="processing")
def process_events(db: Session) -> dict:
    return process_pending(db)


@pipeline("maintenance.retention", "Delete processed events, LLM call records, agent tasks, RAG query logs and run history past retention", every_minutes=24 * 60, stage="monitoring")
def retention(db: Session) -> dict:
    from app.models import AgentTask, Event, LlmCall, PipelineRun, RagQueryLog

    now = datetime.now(UTC)
    ev = db.execute(delete(Event).where(Event.status == "processed", Event.occurred_at < now - timedelta(days=EVENT_RETENTION_DAYS))).rowcount
    llm = db.execute(delete(LlmCall).where(LlmCall.created_at < now - timedelta(days=LLM_CALL_RETENTION_DAYS))).rowcount
    runs = db.execute(delete(PipelineRun).where(PipelineRun.started_at < now - timedelta(days=RUN_RETENTION_DAYS))).rowcount
    # Agent tasks hold the student's request text: kept 30 days for their own history, then deleted.
    tasks = db.execute(delete(AgentTask).where(AgentTask.created_at < now - timedelta(days=AGENT_TASK_RETENTION_DAYS))).rowcount
    rq = db.execute(delete(RagQueryLog).where(RagQueryLog.at < now - timedelta(days=RAG_LOG_RETENTION_DAYS))).rowcount
    return {"events_deleted": ev, "llm_calls_deleted": llm, "runs_deleted": runs, "agent_tasks_deleted": tasks, "rag_query_logs_deleted": rq}


import app.data_engineering.pipelines  # noqa: E402,F401
import app.ml.training.pipelines  # noqa: E402,F401
import app.rag.pipelines  # noqa: E402,F401
