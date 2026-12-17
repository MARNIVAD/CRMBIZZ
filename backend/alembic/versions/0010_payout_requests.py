"""payout requests

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-17 13:05:29.599388
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0010'
down_revision: Union[str, None] = '0009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('payout_requests',
    sa.Column('business_id', sa.UUID(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('status', sa.Enum('pending', 'approved', 'completed', name='payout_status'), server_default='pending', nullable=False),
    sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], name=op.f('fk_payout_requests_business_id_businesses'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_payout_requests'))
    )
    op.create_index(op.f('ix_payout_requests_business_id'), 'payout_requests', ['business_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_payout_requests_business_id'), table_name='payout_requests')
    op.drop_table('payout_requests')
    sa.Enum(name='payout_status').drop(op.get_bind(), checkfirst=True)
