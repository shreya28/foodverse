"""rag knowledge base

Revision ID: 9a4c2e7f5b18
Revises: 6f2b8c4d1e73
Create Date: 2026-12-09 21:00:03.127387
"""
from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '9a4c2e7f5b18'
down_revision: str | None = '6f2b8c4d1e73'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE SCHEMA IF NOT EXISTS rag")
    op.create_table('eval_runs',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('mode', sa.String(length=12), nullable=False),
    sa.Column('cases', sa.Integer(), nullable=False),
    sa.Column('metrics', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    schema='rag'
    )
    op.create_table('query_log',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('mode', sa.String(length=12), nullable=False),
    sa.Column('candidates', sa.Integer(), nullable=False),
    sa.Column('returned', sa.Integer(), nullable=False),
    sa.Column('top_score', sa.Double(), nullable=True),
    sa.Column('grounded', sa.Boolean(), nullable=False),
    sa.Column('answer_source', sa.String(length=12), nullable=False),
    sa.Column('latency_ms', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    schema='rag'
    )
    op.create_index(op.f('ix_rag_query_log_at'), 'query_log', ['at'], unique=False, schema='rag')
    op.create_table('knowledge_documents',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('source_key', sa.String(length=200), nullable=False),
    sa.Column('source_type', sa.String(length=12), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('category', sa.String(length=30), nullable=False),
    sa.Column('visibility', sa.String(length=10), nullable=False),
    sa.Column('owner_user_id', sa.UUID(), nullable=True),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('content_hash', sa.String(length=64), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('trust', sa.String(length=10), nullable=False),
    sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('error', sa.String(length=300), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('indexed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('indexed','failed','archived')", name='ck_kd_status'),
    sa.CheckConstraint("trust IN ('verified','reference')", name='ck_kd_trust'),
    sa.CheckConstraint("visibility = 'public' OR owner_user_id IS NOT NULL", name='ck_kd_private_owner'),
    sa.CheckConstraint("visibility IN ('public','private')", name='ck_kd_visibility'),
    sa.ForeignKeyConstraint(['owner_user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('source_key'),
    schema='rag'
    )
    op.create_index('ix_kd_visibility_owner', 'knowledge_documents', ['visibility', 'owner_user_id'], unique=False, schema='rag')
    op.create_table('knowledge_chunks',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('document_id', sa.UUID(), nullable=False),
    sa.Column('ord', sa.Integer(), nullable=False),
    sa.Column('heading', sa.String(length=200), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('tokens', sa.Integer(), nullable=False),
    sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=768), nullable=True),
    sa.Column('embedding_model', sa.String(length=60), nullable=False),
    sa.Column('search', postgresql.TSVECTOR(), sa.Computed("to_tsvector('english', coalesce(heading, '') || ' ' || content)", persisted=True), nullable=True),
    sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['rag.knowledge_documents.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    schema='rag'
    )
    op.create_index('ix_kc_document', 'knowledge_chunks', ['document_id', 'ord'], unique=False, schema='rag')
    op.create_index('ix_kc_embedding', 'knowledge_chunks', ['embedding'], unique=False, schema='rag', postgresql_using='hnsw', postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.create_index('ix_kc_search', 'knowledge_chunks', ['search'], unique=False, schema='rag', postgresql_using='gin')


def downgrade() -> None:
    op.drop_index('ix_kc_search', table_name='knowledge_chunks', schema='rag', postgresql_using='gin')
    op.drop_index('ix_kc_embedding', table_name='knowledge_chunks', schema='rag', postgresql_using='hnsw', postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.drop_index('ix_kc_document', table_name='knowledge_chunks', schema='rag')
    op.drop_table('knowledge_chunks', schema='rag')
    op.drop_index('ix_kd_visibility_owner', table_name='knowledge_documents', schema='rag')
    op.drop_table('knowledge_documents', schema='rag')
    op.drop_index(op.f('ix_rag_query_log_at'), table_name='query_log', schema='rag')
    op.drop_table('query_log', schema='rag')
    op.drop_table('eval_runs', schema='rag')
