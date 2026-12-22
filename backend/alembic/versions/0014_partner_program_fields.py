"""partner program: business partner fields and the client discount window

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-22 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("businesses", sa.Column("is_partner", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("businesses", sa.Column("is_leader", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("businesses", sa.Column("referred_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("businesses", sa.Column("discount_ends_at", sa.DateTime(timezone=True), nullable=True))
    # Businesses that were already attached to a partner: the 12-month commission window starts at their creation,
    # the same moment the existing commission rule (referral_commission.py) already measures from. Without this a
    # NULL referred_at would silently end their commissions.
    op.execute("UPDATE businesses SET referred_at = created_at WHERE referred_by_id IS NOT NULL")


def downgrade() -> None:
    op.drop_column("businesses", "discount_ends_at")
    op.drop_column("businesses", "referred_at")
    op.drop_column("businesses", "is_leader")
    op.drop_column("businesses", "is_partner")
