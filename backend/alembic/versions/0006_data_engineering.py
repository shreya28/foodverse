"""data engineering layers

Revision ID: 3d9a1f6c8e52
Revises: 0b5c7e9d2a41
Create Date: 2026-12-09 20:28:39.585327
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '3d9a1f6c8e52'
down_revision: str | None = '0b5c7e9d2a41'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


SCHEMAS = ("ingest", "analytics", "features", "ml", "rag")


def upgrade() -> None:
    for schema in SCHEMAS:
        op.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    op.create_table('data_quality_results',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('run_id', sa.UUID(), nullable=False),
    sa.Column('checked_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('dataset', sa.String(length=60), nullable=False),
    sa.Column('check', sa.String(length=60), nullable=False),
    sa.Column('status', sa.String(length=8), nullable=False),
    sa.Column('metric', sa.Float(), nullable=True),
    sa.Column('threshold', sa.Float(), nullable=True),
    sa.Column('details', sa.Text(), nullable=False),
    sa.Column('remediation', sa.Text(), nullable=False),
    sa.CheckConstraint("status IN ('pass','warn','fail')", name='ck_dq_status'),
    sa.PrimaryKeyConstraint('id'),
    schema='analytics'
    )
    op.create_index(op.f('ix_analytics_data_quality_results_run_id'), 'data_quality_results', ['run_id'], unique=False, schema='analytics')
    op.create_table('recommendation_daily',
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.Column('model_version', sa.String(length=40), nullable=False),
    sa.Column('shown', sa.Integer(), nullable=False),
    sa.Column('clicked', sa.Integer(), nullable=False),
    sa.Column('selected', sa.Integer(), nullable=False),
    sa.Column('dismissed', sa.Integer(), nullable=False),
    sa.Column('rated_up', sa.Integer(), nullable=False),
    sa.Column('rated_down', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('day', 'source', 'model_version'),
    schema='analytics'
    )
    op.create_table('feature_stats',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('feature', sa.String(length=60), nullable=False),
    sa.Column('computed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('role', sa.String(length=10), nullable=False),
    sa.Column('n', sa.Integer(), nullable=False),
    sa.Column('missing_rate', sa.Float(), nullable=False),
    sa.Column('mean', sa.Float(), nullable=True),
    sa.Column('std', sa.Float(), nullable=True),
    sa.Column('histogram', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('psi', sa.Float(), nullable=True),
    sa.CheckConstraint("role IN ('reference','current')", name='ck_feature_stat_role'),
    sa.PrimaryKeyConstraint('id'),
    schema='features'
    )
    op.create_index('ix_feature_stats_feature', 'feature_stats', ['feature', 'computed_at'], unique=False, schema='features')
    op.create_table('ingested_records',
    sa.Column('source', sa.String(length=40), nullable=False),
    sa.Column('natural_key', sa.String(length=160), nullable=False),
    sa.Column('content_hash', sa.String(length=64), nullable=False),
    sa.Column('contract_version', sa.SmallInteger(), nullable=False),
    sa.Column('first_seen_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_changed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('source', 'natural_key'),
    schema='ingest'
    )
    op.create_table('quarantined_records',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('source', sa.String(length=40), nullable=False),
    sa.Column('natural_key', sa.String(length=160), nullable=False),
    sa.Column('raw', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('reason', sa.String(length=30), nullable=False),
    sa.Column('errors', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('open','reprocessed','discarded')", name='ck_quarantine_status'),
    sa.PrimaryKeyConstraint('id'),
    schema='ingest'
    )
    op.create_index('ix_quarantine_source_status', 'quarantined_records', ['source', 'status'], unique=False, schema='ingest')
    op.create_table('notifications',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=True),
    sa.Column('audience', sa.String(length=10), nullable=False),
    sa.Column('kind', sa.String(length=40), nullable=False),
    sa.Column('title', sa.String(length=140), nullable=False),
    sa.Column('body', sa.String(length=400), nullable=False),
    sa.Column('dedupe_key', sa.String(length=160), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("audience IN ('student','admin')", name='ck_notification_audience'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('dedupe_key'),
    schema='analytics'
    )
    op.create_index('ix_notifications_user', 'notifications', ['user_id', 'created_at'], unique=False, schema='analytics')
    op.create_table('user_spend_daily',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('category', sa.String(length=30), nullable=False),
    sa.Column('amount', sa.Float(), nullable=False),
    sa.Column('n', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'day', 'category'),
    schema='analytics'
    )
    op.create_table('user_features',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('cuisine_affinity', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('flavour_affinity', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('category_affinity', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('price_mean', sa.Float(), nullable=True),
    sa.Column('price_std', sa.Float(), nullable=True),
    sa.Column('n_interactions', sa.Integer(), nullable=False),
    sa.Column('spend_30d', sa.Float(), nullable=False),
    sa.Column('active_days_30d', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id'),
    schema='features'
    )
    op.create_table('approval_requests',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.String(length=30), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('requested_by', sa.String(length=60), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('decided_by', sa.UUID(), nullable=True),
    sa.Column('note', sa.String(length=300), nullable=False),
    sa.CheckConstraint("kind IN ('model_promotion','schema_change','data_deletion','destructive_migration')", name='ck_approval_kind'),
    sa.CheckConstraint("status IN ('pending','approved','rejected')", name='ck_approval_status'),
    sa.ForeignKeyConstraint(['decided_by'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    schema='ingest'
    )
    op.create_table('schema_observations',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('source', sa.String(length=40), nullable=False),
    sa.Column('field', sa.String(length=80), nullable=False),
    sa.Column('change', sa.String(length=20), nullable=False),
    sa.Column('breaking', sa.Boolean(), nullable=False),
    sa.Column('sample', sa.String(length=200), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('seen_count', sa.Integer(), nullable=False),
    sa.Column('first_seen_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('decided_by', sa.UUID(), nullable=True),
    sa.CheckConstraint("status IN ('pending','accepted','rejected')", name='ck_schema_obs_status'),
    sa.ForeignKeyConstraint(['decided_by'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    schema='ingest'
    )
    op.create_index('uq_schema_obs', 'schema_observations', ['source', 'field', 'change'], unique=True, schema='ingest')
    op.create_table('item_demand_hourly',
    sa.Column('bucket', sa.DateTime(timezone=True), nullable=False),
    sa.Column('food_item_id', sa.UUID(), nullable=False),
    sa.Column('cuisine', sa.String(length=40), nullable=False),
    sa.Column('views', sa.Integer(), nullable=False),
    sa.Column('saves', sa.Integer(), nullable=False),
    sa.Column('shown', sa.Integer(), nullable=False),
    sa.Column('selected', sa.Integer(), nullable=False),
    sa.Column('purchases', sa.Integer(), nullable=False),
    sa.Column('is_synthetic', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['food_item_id'], ['food_items.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('bucket', 'food_item_id', 'is_synthetic'),
    schema='analytics'
    )
    op.create_index('ix_demand_cuisine_bucket', 'item_demand_hourly', ['cuisine', 'bucket'], unique=False, schema='analytics')
    op.create_table('item_features',
    sa.Column('food_item_id', sa.UUID(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('price', sa.Float(), nullable=False),
    sa.Column('popularity_7d', sa.Float(), nullable=False),
    sa.Column('shown_30d', sa.Integer(), nullable=False),
    sa.Column('ctr_30d', sa.Float(), nullable=True),
    sa.Column('select_rate_30d', sa.Float(), nullable=True),
    sa.ForeignKeyConstraint(['food_item_id'], ['food_items.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('food_item_id'),
    schema='features'
    )
    op.create_table('user_item_interactions',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('food_item_id', sa.UUID(), nullable=False),
    sa.Column('views', sa.Integer(), nullable=False),
    sa.Column('saves', sa.Integer(), nullable=False),
    sa.Column('shown', sa.Integer(), nullable=False),
    sa.Column('clicks', sa.Integer(), nullable=False),
    sa.Column('selects', sa.Integer(), nullable=False),
    sa.Column('dismisses', sa.Integer(), nullable=False),
    sa.Column('rated_up', sa.Integer(), nullable=False),
    sa.Column('rated_down', sa.Integer(), nullable=False),
    sa.Column('purchases', sa.Integer(), nullable=False),
    sa.Column('last_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['food_item_id'], ['food_items.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'food_item_id'),
    schema='features'
    )


def downgrade() -> None:
    op.drop_table('user_item_interactions', schema='features')
    op.drop_table('item_features', schema='features')
    op.drop_index('ix_demand_cuisine_bucket', table_name='item_demand_hourly', schema='analytics')
    op.drop_table('item_demand_hourly', schema='analytics')
    op.drop_index('uq_schema_obs', table_name='schema_observations', schema='ingest')
    op.drop_table('schema_observations', schema='ingest')
    op.drop_table('approval_requests', schema='ingest')
    op.drop_table('user_features', schema='features')
    op.drop_table('user_spend_daily', schema='analytics')
    op.drop_index('ix_notifications_user', table_name='notifications', schema='analytics')
    op.drop_table('notifications', schema='analytics')
    op.drop_index('ix_quarantine_source_status', table_name='quarantined_records', schema='ingest')
    op.drop_table('quarantined_records', schema='ingest')
    op.drop_table('ingested_records', schema='ingest')
    op.drop_index('ix_feature_stats_feature', table_name='feature_stats', schema='features')
    op.drop_table('feature_stats', schema='features')
    op.drop_table('recommendation_daily', schema='analytics')
    op.drop_index(op.f('ix_analytics_data_quality_results_run_id'), table_name='data_quality_results', schema='analytics')
    op.drop_table('data_quality_results', schema='analytics')
    for schema in reversed(SCHEMAS):
        op.execute(f"DROP SCHEMA IF EXISTS {schema}")
