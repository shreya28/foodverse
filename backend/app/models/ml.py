"""Model registry (schema `ml`).

Artifacts are NumPy arrays saved with `np.savez_compressed` (allow_pickle=False) plus JSON
parameters: no pickled Python objects are ever stored or loaded.
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, LargeBinary, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ModelVersion(Base):
    __tablename__ = "model_versions"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(40), nullable=False)  # recommender | demand_forecast | budget_forecast
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="candidate")
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    promoted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    params: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # What the model was trained and evaluated on, including whether the data was synthetic.
    data_summary: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    artifact: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    __table_args__ = (
        CheckConstraint("status IN ('candidate','production','archived','rejected')", name="ck_model_status"),
        Index("uq_model_version", "name", "version", unique=True),
        Index("ix_model_name_status", "name", "status"),
        {"schema": "ml"},
    )
