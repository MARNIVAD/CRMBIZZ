"""client source

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-10 11:30:00.947548
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0005'
down_revision: Union[str, None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1) nullable first, so the ALTER succeeds on a table that already has rows.
    op.add_column('clients', sa.Column('source', sa.String(length=30), nullable=True))

    # 2) every client that exists before this migration was added by hand / via the API.
    op.execute("UPDATE clients SET source = 'manual' WHERE source IS NULL")

    # 3) enforce NOT NULL; keep the server default in line with the model.
    op.alter_column(
        'clients',
        'source',
        existing_type=sa.String(length=30),
        nullable=False,
        server_default='manual',
    )


def downgrade() -> None:
    op.drop_column('clients', 'source')
