"""click tracking for business referral links and QR codes

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-18 12:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "click_tracking",
        sa.Column("business_id", sa.UUID(), nullable=False),
        sa.Column("source", sa.Enum("link", "qr", name="click_source"), nullable=False),
        sa.Column("clicked_at", sa.DateTime(timezone=True), server_default="now()", nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_click_tracking_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_click_tracking")),
    )
    op.create_index(op.f("ix_click_tracking_business_id"), "click_tracking", ["business_id"], unique=False)
    op.create_index(op.f("ix_click_tracking_clicked_at"), "click_tracking", ["clicked_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_click_tracking_clicked_at"), table_name="click_tracking")
    op.drop_index(op.f("ix_click_tracking_business_id"), table_name="click_tracking")
    op.drop_table("click_tracking")
    sa.Enum(name="click_source").drop(op.get_bind(), checkfirst=True)
