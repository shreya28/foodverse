"""ml model registry

Revision ID: 6f2b8c4d1e73
Revises: 3d9a1f6c8e52
Create Date: 2026-12-09 20:36:52.149711
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '6f2b8c4d1e73'
down_revision: str | None = '3d9a1f6c8e52'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS ml")
    op.create_table('model_versions',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=40), nullable=False),
    sa.Column('version', sa.String(length=40), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('trained_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('promoted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('params', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('metrics', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('data_summary', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('artifact', sa.LargeBinary(), nullable=False),
    sa.CheckConstraint("status IN ('candidate','production','archived','rejected')", name='ck_model_status'),
    sa.PrimaryKeyConstraint('id'),
    schema='ml'
    )
    op.create_index('ix_model_name_status', 'model_versions', ['name', 'status'], unique=False, schema='ml')
    op.create_index('uq_model_version', 'model_versions', ['name', 'version'], unique=True, schema='ml')


def downgrade() -> None:
    op.drop_index('uq_model_version', table_name='model_versions', schema='ml')
    op.drop_index('ix_model_name_status', table_name='model_versions', schema='ml')
    op.drop_table('model_versions', schema='ml')
