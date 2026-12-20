"""clients: activity tracking (last_activity_at, is_archived, bounce_count) for the client quota

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-20 16:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: Union[str, None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("clients", sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("clients", sa.Column("is_archived", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("clients", sa.Column("bounce_count", sa.Integer(), server_default="0", nullable=False))
    # Existing clients: their last activity is their creation time (a fresh NULL would count them as inactive).
    op.execute("UPDATE clients SET last_activity_at = created_at")


def downgrade() -> None:
    op.drop_column("clients", "bounce_count")
    op.drop_column("clients", "is_archived")
    op.drop_column("clients", "last_activity_at")
