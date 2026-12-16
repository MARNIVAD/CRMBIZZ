"""business qr_token

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-10 10:54:34.642341
"""
import secrets
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0004'
down_revision: Union[str, None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1) nullable first: a NOT NULL column without a default would fail on a table with rows.
    op.add_column('businesses', sa.Column('qr_token', sa.String(length=64), nullable=True))

    # 2) backfill every existing business with its own random token (256 bits: collisions are
    #    impossible in practice; the unique index below is the final guard).
    bind = op.get_bind()
    for (business_id,) in bind.execute(sa.text("SELECT id FROM businesses")).fetchall():
        bind.execute(
            sa.text("UPDATE businesses SET qr_token = :token WHERE id = :id"),
            {"token": secrets.token_urlsafe(32), "id": business_id},
        )

    # 3) enforce NOT NULL + unique index.
    op.alter_column('businesses', 'qr_token', existing_type=sa.String(length=64), nullable=False)
    op.create_index(op.f('ix_businesses_qr_token'), 'businesses', ['qr_token'], unique=True)


def downgrade() -> None:
    op.drop_index(op.f('ix_businesses_qr_token'), table_name='businesses')
    op.drop_column('businesses', 'qr_token')
