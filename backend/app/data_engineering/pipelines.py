"""Data engineering pipelines (registered with the job runner)."""

from sqlalchemy.orm import Session

import app.data_engineering.handlers  # noqa: F401  (registers event handlers)
from app.core.config import get_settings
from app.data_engineering import aggregates, ingestion, monitoring, quality
from app.tasks.registry import pipeline


@pipeline("ingest.catalogue", "Validate and load the food catalogue from its source (demo seed file in demo mode)",
          every_minutes=24 * 60, stage="ingestion")
def ingest_catalogue(db: Session) -> dict:
    if get_settings().data_mode != "demo":
        # The Swiggy MCP adapter is read-only discovery and is not authorised here: nothing to load.
        return {"skipped": "catalogue ingestion runs only from the demo source; no authorised live feed is connected"}
    return ingestion.ingest(db, "catalogue.food_items", ingestion.demo_catalogue_records())


@pipeline("analytics.aggregate", "Rebuild hourly demand, daily spend and daily recommendation metrics",
          every_minutes=15, stage="processing")
def analytics_aggregate(db: Session) -> dict:
    return {"demand_rows": aggregates.refresh_demand(db), "spend_rows": aggregates.refresh_spend(db),
            "recommendation_rows": aggregates.refresh_recommendation_daily(db)}


@pipeline("features.refresh", "Rebuild the ML feature layer (interactions, user and item features)",
          every_minutes=60, stage="processing")
def features_refresh(db: Session) -> dict:
    return {"interactions": aggregates.rebuild_interactions(db), "users": aggregates.rebuild_user_features(db),
            "items": aggregates.rebuild_item_features(db)}


@pipeline("quality.check", "Data quality checks with remediation suggestions", every_minutes=60, stage="monitoring")
def quality_check(db: Session) -> dict:
    return quality.run_checks(db)


@pipeline("monitor.pipelines", "Detect failed or delayed pipelines; run safe recoveries; alert admins",
          every_minutes=10, max_attempts=1, stage="monitoring")
def monitor_pipelines(db: Session) -> dict:
    return monitoring.monitor_pipelines(db)


@pipeline("monitor.features", "Feature drift (PSI) and missing-value monitoring for model inputs",
          every_minutes=24 * 60, stage="monitoring")
def monitor_features(db: Session) -> dict:
    return monitoring.monitor_features(db)


@pipeline("last_call.expiry", "Flag Last Call listings in their final 30 minutes", every_minutes=5, stage="processing")
def last_call_expiry(db: Session) -> dict:
    return monitoring.last_call_expiry(db)


@pipeline("ingest.reprocess_catalogue", "Reprocess open quarantined catalogue records (run after a fix)", stage="ingestion")
def reprocess_catalogue(db: Session) -> dict:
    return ingestion.reprocess_quarantine(db, "catalogue.food_items")
