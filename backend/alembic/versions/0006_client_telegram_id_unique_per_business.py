"""client telegram_id unique per business

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-10 11:35:45.903979
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0006'
down_revision: Union[str, None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # POST /clients accepted any telegram_id until now, so duplicates may exist. Merging or
    # clearing someone's clients automatically is a data decision, not a migration's: fail with
    # an actionable message instead of a bare "could not create unique index".
    bind = op.get_bind()
    duplicates = bind.execute(
        sa.text(
            """
            SELECT business_id, telegram_id, count(*) AS n
            FROM clients
            WHERE telegram_id IS NOT NULL
            GROUP BY business_id, telegram_id
            HAVING count(*) > 1
            ORDER BY n DESC
            LIMIT 10
            """
        )
    ).fetchall()
    if duplicates:
        listing = "; ".join(f"business={row[0]} telegram_id={row[1]} x{row[2]}" for row in duplicates)
        raise RuntimeError(
            "Cannot create unique index (business_id, telegram_id): duplicate clients exist "
            f"(first 10 groups: {listing}). Merge or delete the duplicates, then re-run the migration."
        )

    op.create_index(
        'uq_clients_business_id_telegram_id',
        'clients',
        ['business_id', 'telegram_id'],
        unique=True,
        postgresql_where=sa.text('telegram_id IS NOT NULL'),
    )


def downgrade() -> None:
    op.drop_index(
        'uq_clients_business_id_telegram_id',
        table_name='clients',
        postgresql_where=sa.text('telegram_id IS NOT NULL'),
    )
