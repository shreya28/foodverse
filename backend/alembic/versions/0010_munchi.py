"""munchi

Revision ID: d8b3f0a6c215
Revises: c5e1a9d3f724
Create Date: 2026-12-22 15:30:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'd8b3f0a6c215'
down_revision: str | None = 'c5e1a9d3f724'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS agents")
    op.create_table('munchi_conversations',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.String(length=120), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    schema='agents'
    )
    op.create_index('ix_munchi_conv_user', 'munchi_conversations', ['user_id', 'updated_at'], unique=False, schema='agents')
    op.create_table('munchi_messages',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('conversation_id', sa.UUID(), nullable=False),
    sa.Column('role', sa.String(length=12), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('meta', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("role IN ('user','assistant')", name='ck_munchi_message_role'),
    sa.ForeignKeyConstraint(['conversation_id'], ['agents.munchi_conversations.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    schema='agents'
    )
    op.create_index('ix_munchi_msg_conv', 'munchi_messages', ['conversation_id', 'created_at'], unique=False, schema='agents')
    op.create_table('munchi_settings',
    sa.Column('key', sa.String(length=40), nullable=False),
    sa.Column('value', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('key'),
    schema='agents'
    )


def downgrade() -> None:
    op.drop_table('munchi_settings', schema='agents')
    op.drop_index('ix_munchi_msg_conv', table_name='munchi_messages', schema='agents')
    op.drop_table('munchi_messages', schema='agents')
    op.drop_index('ix_munchi_conv_user', table_name='munchi_conversations', schema='agents')
    op.drop_table('munchi_conversations', schema='agents')
