"""ai_usage: daily Crave AI message counts

Revision ID: 5c1e0a7b9d24
Revises: df377f7d2aba
Create Date: 2026-12-08 15:10:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '5c1e0a7b9d24'
down_revision: str | None = 'df377f7d2aba'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'ai_usage',
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('key', sa.String(length=80), nullable=False),
        sa.Column('count', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('day', 'key'),
    )


def downgrade() -> None:
    op.drop_table('ai_usage')
