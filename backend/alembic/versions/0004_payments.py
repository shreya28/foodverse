"""payments (Razorpay test mode) and pending_payment statuses

Revision ID: 8e2f4d6a1b37
Revises: 5c1e0a7b9d24
Create Date: 2026-12-08 16:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '8e2f4d6a1b37'
down_revision: str | None = '5c1e0a7b9d24'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'payments',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('purpose', sa.String(length=30), nullable=False),
        sa.Column('ref_id', sa.UUID(), nullable=False),
        sa.Column('amount_paise', sa.Integer(), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('log_expense', sa.Boolean(), nullable=False),
        sa.Column('razorpay_order_id', sa.String(length=40), nullable=False),
        sa.Column('razorpay_payment_id', sa.String(length=40), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('amount_paise > 0', name='ck_payment_amount'),
        sa.CheckConstraint("purpose IN ('experience_booking','last_call_reservation')", name='ck_payment_purpose'),
        sa.CheckConstraint("status IN ('created','paid','cancelled')", name='ck_payment_status'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('razorpay_order_id'),
    )
    op.create_index(op.f('ix_payments_ref_id'), 'payments', ['ref_id'], unique=False)
    op.drop_constraint('ck_booking_status', 'experience_bookings', type_='check')
    op.create_check_constraint('ck_booking_status', 'experience_bookings', "status IN ('pending_payment','confirmed','cancelled')")
    op.drop_constraint('ck_reservation_status', 'surplus_reservations', type_='check')
    op.create_check_constraint('ck_reservation_status', 'surplus_reservations', "status IN ('pending_payment','reserved','collected','cancelled')")


def downgrade() -> None:
    op.execute("UPDATE experience_bookings SET status = 'cancelled' WHERE status = 'pending_payment'")
    op.execute("UPDATE surplus_reservations SET status = 'cancelled' WHERE status = 'pending_payment'")
    op.drop_constraint('ck_reservation_status', 'surplus_reservations', type_='check')
    op.create_check_constraint('ck_reservation_status', 'surplus_reservations', "status IN ('reserved','collected','cancelled')")
    op.drop_constraint('ck_booking_status', 'experience_bookings', type_='check')
    op.create_check_constraint('ck_booking_status', 'experience_bookings', "status IN ('confirmed','cancelled')")
    op.drop_index(op.f('ix_payments_ref_id'), table_name='payments')
    op.drop_table('payments')
