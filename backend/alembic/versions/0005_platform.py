"""platform: admin role, audit log, events, pipeline runs, llm calls

Revision ID: 0b5c7e9d2a41
Revises: 8e2f4d6a1b37
Create Date: 2026-12-09 20:17:10.711634
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0b5c7e9d2a41'
down_revision: str | None = '8e2f4d6a1b37'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # pgvector for the RAG knowledge base (Neon and the local pgvector image both ship it).
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table('llm_calls',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('provider', sa.String(length=20), nullable=False),
    sa.Column('model', sa.String(length=80), nullable=False),
    sa.Column('prompt', sa.String(length=40), nullable=False),
    sa.Column('prompt_version', sa.SmallInteger(), nullable=False),
    sa.Column('ok', sa.Boolean(), nullable=False),
    sa.Column('error', sa.String(length=120), nullable=False),
    sa.Column('latency_ms', sa.Integer(), nullable=False),
    sa.Column('input_tokens', sa.Integer(), nullable=True),
    sa.Column('output_tokens', sa.Integer(), nullable=True),
    sa.Column('est_cost_usd', sa.Float(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_llm_calls_created', 'llm_calls', ['created_at'], unique=False)
    op.create_table('pipeline_runs',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('pipeline', sa.String(length=60), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('trigger', sa.String(length=12), nullable=False),
    sa.Column('attempt', sa.SmallInteger(), nullable=False),
    sa.Column('retry_of', sa.UUID(), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('duration_ms', sa.Integer(), nullable=True),
    sa.Column('stats', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('error', sa.String(length=500), nullable=False),
    sa.CheckConstraint("status IN ('running', 'succeeded', 'failed', 'abandoned')", name='ck_run_status'),
    sa.CheckConstraint("trigger IN ('schedule','admin','cli','retry','test')", name='ck_run_trigger'),
    sa.ForeignKeyConstraint(['retry_of'], ['pipeline_runs.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_runs_pipeline_started', 'pipeline_runs', ['pipeline', 'started_at'], unique=False)
    op.create_table('admin_audit_log',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('actor_id', sa.UUID(), nullable=True),
    sa.Column('action', sa.String(length=60), nullable=False),
    sa.Column('target', sa.String(length=120), nullable=False),
    sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_audit_created', 'admin_audit_log', ['created_at'], unique=False)
    op.create_table('events',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('type', sa.String(length=40), nullable=False),
    sa.Column('schema_version', sa.SmallInteger(), nullable=False),
    sa.Column('occurred_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=True),
    sa.Column('entity_type', sa.String(length=30), nullable=False),
    sa.Column('entity_id', sa.String(length=64), nullable=False),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('dedupe_key', sa.String(length=120), nullable=True),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('attempts', sa.SmallInteger(), nullable=False),
    sa.Column('last_error', sa.String(length=300), nullable=False),
    sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('pending', 'processed', 'failed', 'quarantined')", name='ck_event_status'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('dedupe_key')
    )
    op.create_index('ix_events_pending', 'events', ['occurred_at'], unique=False, postgresql_where=sa.text("status IN ('pending','failed')"))
    op.create_index('ix_events_type_time', 'events', ['type', 'occurred_at'], unique=False)
    op.create_index('ix_events_user_time', 'events', ['user_id', 'occurred_at'], unique=False)
    op.add_column('users', sa.Column('role', sa.String(length=10), server_default='student', nullable=False))
    op.create_check_constraint('ck_users_role', 'users', "role IN ('student','admin')")


def downgrade() -> None:
    op.drop_constraint('ck_users_role', 'users', type_='check')
    op.drop_column('users', 'role')
    op.drop_index('ix_events_user_time', table_name='events')
    op.drop_index('ix_events_type_time', table_name='events')
    op.drop_index('ix_events_pending', table_name='events', postgresql_where=sa.text("status IN ('pending','failed')"))
    op.drop_table('events')
    op.drop_index('ix_audit_created', table_name='admin_audit_log')
    op.drop_table('admin_audit_log')
    op.drop_index('ix_runs_pipeline_started', table_name='pipeline_runs')
    op.drop_table('pipeline_runs')
    op.drop_index('ix_llm_calls_created', table_name='llm_calls')
    op.drop_table('llm_calls')
