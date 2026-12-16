"""client promo_code

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-10 09:35:21.610320
"""
import secrets
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0003'
down_revision: Union[str, None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # same as app.services.codes (frozen copy: migrations must not depend on app code)
_CODE_LENGTH = 8


def _random_code(rng: "secrets.SystemRandom") -> str:
    return "".join(rng.choice(_ALPHABET) for _ in range(_CODE_LENGTH))


def upgrade() -> None:
    # 1) nullable first: a NOT NULL column without a default would fail on a table with rows.
    op.add_column('clients', sa.Column('promo_code', sa.String(length=16), nullable=True))

    # 2) backfill existing clients with unique codes.
    bind = op.get_bind()
    rng = secrets.SystemRandom()
    used: set[str] = set()
    for (client_id,) in bind.execute(sa.text("SELECT id FROM clients")).fetchall():
        code = _random_code(rng)
        while code in used:
            code = _random_code(rng)
        used.add(code)
        bind.execute(
            sa.text("UPDATE clients SET promo_code = :code WHERE id = :id"),
            {"code": code, "id": client_id},
        )

    # 3) enforce the constraint + unique index.
    op.alter_column('clients', 'promo_code', existing_type=sa.String(length=16), nullable=False)
    op.create_index(op.f('ix_clients_promo_code'), 'clients', ['promo_code'], unique=True)


def downgrade() -> None:
    op.drop_index(op.f('ix_clients_promo_code'), table_name='clients')
    op.drop_column('clients', 'promo_code')
