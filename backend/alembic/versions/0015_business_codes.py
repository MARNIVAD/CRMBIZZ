"""business codes: 4-digit PART-XXXX (partner) and KASSA-XXXX (till) codes, kept apart by code_type

Additive only: the existing codes (businesses.referral_code, clients.promo_code, message_logs.promo_code) stay as they
are and keep working. The new table starts empty, so there is nothing to backfill: old codes are simply not moved.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-28 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "business_codes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code_type", sa.String(length=10), nullable=False),
        sa.Column("code", sa.String(length=4), nullable=False),
        sa.Column("redeemed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("code_type IN ('partner', 'kassa')", name="ck_business_codes_code_type_valid"),
        sa.CheckConstraint("code ~ '^[0-9]{4}$'", name="ck_business_codes_code_is_4_digits"),
    )
    op.create_index(op.f("ix_business_codes_business_id"), "business_codes", ["business_id"], unique=False)
    op.create_index(
        "uq_business_codes_business_type_code",
        "business_codes",
        ["business_id", "code_type", "code"],
        unique=True,
    )
    op.create_index(
        "uq_business_codes_partner_code",
        "business_codes",
        ["code"],
        unique=True,
        postgresql_where=sa.text("code_type = 'partner'"),
    )


def downgrade() -> None:
    op.drop_index("uq_business_codes_partner_code", table_name="business_codes")
    op.drop_index("uq_business_codes_business_type_code", table_name="business_codes")
    op.drop_index(op.f("ix_business_codes_business_id"), table_name="business_codes")
    op.drop_table("business_codes")
