"""users.is_first_launch: the owner's onboarding guide is sent once

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-18 14:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: Union[str, None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Existing users have already been using the app: they must not receive the guide, so the default
    # is applied as true only to rows created afterwards. The server default covers new inserts.
    op.add_column(
        "users",
        sa.Column("is_first_launch", sa.Boolean(), server_default="true", nullable=False),
    )
    op.execute("UPDATE users SET is_first_launch = false")


def downgrade() -> None:
    op.drop_column("users", "is_first_launch")
