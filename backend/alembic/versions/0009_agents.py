"""agents

Revision ID: c5e1a9d3f724
Revises: 9a4c2e7f5b18
Create Date: 2026-12-09 21:10:07.451348
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'c5e1a9d3f724'
down_revision: str | None = '9a4c2e7f5b18'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS agents")
    op.create_table('tasks',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('message', sa.String(length=500), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('planner', sa.String(length=12), nullable=False),
    sa.Column('plan', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('error', sa.String(length=300), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('duration_ms', sa.Integer(), nullable=True),
    sa.CheckConstraint("status IN ('running','succeeded','partial','failed')", name='ck_agent_task_status'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    schema='agents'
    )
    op.create_index('ix_agent_tasks_user', 'tasks', ['user_id', 'created_at'], unique=False, schema='agents')
    op.create_table('actions',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('task_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.String(length=30), nullable=False),
    sa.Column('summary', sa.String(length=200), nullable=False),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.CheckConstraint("kind IN ('log_expense')", name='ck_agent_action_kind'),
    sa.CheckConstraint("status IN ('proposed','confirmed','declined','expired')", name='ck_agent_action_status'),
    sa.ForeignKeyConstraint(['task_id'], ['agents.tasks.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    schema='agents'
    )
    op.create_table('steps',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('task_id', sa.UUID(), nullable=False),
    sa.Column('ord', sa.Integer(), nullable=False),
    sa.Column('agent', sa.String(length=30), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('duration_ms', sa.Integer(), nullable=False),
    sa.Column('tools', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('output', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('error', sa.String(length=300), nullable=False),
    sa.CheckConstraint("status IN ('succeeded','failed','timed_out','skipped')", name='ck_agent_step_status'),
    sa.ForeignKeyConstraint(['task_id'], ['agents.tasks.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    schema='agents'
    )
    op.create_index('ix_agent_steps_task', 'steps', ['task_id', 'ord'], unique=False, schema='agents')


def downgrade() -> None:
    op.drop_index('ix_agent_steps_task', table_name='steps', schema='agents')
    op.drop_table('steps', schema='agents')
    op.drop_table('actions', schema='agents')
    op.drop_index('ix_agent_tasks_user', table_name='tasks', schema='agents')
    op.drop_table('tasks', schema='agents')
    op.execute("DROP SCHEMA IF EXISTS agents")
