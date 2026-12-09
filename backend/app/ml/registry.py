"""Model registry: store versions, load the production version, and promote only with approval."""

import io
import json
import logging
import uuid
from datetime import UTC, datetime

import numpy as np
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.approvals import executor, request_approval
from app.core.errors import AppError

log = logging.getLogger("foodverse.ml")


def pack(arrays: dict[str, np.ndarray]) -> bytes:
    buf = io.BytesIO()
    np.savez_compressed(buf, **arrays)
    return buf.getvalue()


def unpack(blob: bytes) -> dict[str, np.ndarray]:
    with np.load(io.BytesIO(blob), allow_pickle=False) as z:  # never unpickle
        return {k: z[k] for k in z.files}


def register(db: Session, name: str, params: dict, metrics: dict, data_summary: dict, arrays: dict[str, np.ndarray]) -> "object":
    from app.models.ml import ModelVersion

    version = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    mv = ModelVersion(name=name, version=version, status="candidate", params=json.loads(json.dumps(params, default=float)),
                      metrics=json.loads(json.dumps(metrics, default=float)), data_summary=data_summary, artifact=pack(arrays))
    db.add(mv)
    db.flush()
    return mv


def production(db: Session, name: str):
    from app.models.ml import ModelVersion

    return db.scalar(select(ModelVersion).where(ModelVersion.name == name, ModelVersion.status == "production")
                     .order_by(ModelVersion.promoted_at.desc()).limit(1))


_cache: dict[uuid.UUID, dict[str, np.ndarray]] = {}  # artifacts are immutable per version id


def load_production(db: Session, name: str) -> tuple["object | None", dict[str, np.ndarray] | None]:
    mv = production(db, name)
    if mv is None:
        return None, None
    if mv.id not in _cache:
        if len(_cache) >= 6:
            _cache.clear()
        _cache[mv.id] = unpack(mv.artifact)
    return mv, _cache[mv.id]


def propose_promotion(db: Session, mv, primary_metric: str, higher_is_better: bool = True) -> dict:
    """File an approval request to promote a candidate when it beats production on the primary metric.
    The model is NOT promoted until an administrator approves."""
    current = production(db, mv.name)
    new_value = mv.metrics.get("model", {}).get(primary_metric)
    cur_value = current.metrics.get("model", {}).get(primary_metric) if current else None
    better = cur_value is None or (new_value is not None and (new_value > cur_value if higher_is_better else new_value < cur_value))
    if not better:
        mv.status = "rejected"
        return {"proposed": False, "reason": f"{primary_metric} {new_value} does not beat production {cur_value}"}
    filed = request_approval(
        db, "model_promotion",
        f"Promote {mv.name} {mv.version} ({primary_metric} {new_value} vs {cur_value if cur_value is not None else 'none in production'})",
        {"model_id": str(mv.id), "name": mv.name, "version": mv.version, "metric": primary_metric,
         "candidate": new_value, "production": cur_value, "synthetic_evaluation": bool(mv.data_summary.get("synthetic"))},
        requested_by=f"ml.train_{mv.name}",
    )
    return {"proposed": filed}


@executor("model_promotion")
def _promote(db: Session, payload: dict) -> dict:
    from app.models.ml import ModelVersion

    mv = db.get(ModelVersion, uuid.UUID(payload["model_id"]))
    if mv is None or mv.status != "candidate":
        raise AppError(409, "not_promotable", "This model version is no longer a candidate.")
    db.execute(update(ModelVersion).where(ModelVersion.name == mv.name, ModelVersion.status == "production").values(status="archived"))
    mv.status, mv.promoted_at = "production", datetime.now(UTC)
    log.info("promoted %s %s", mv.name, mv.version)
    return {"promoted": f"{mv.name} {mv.version}"}
