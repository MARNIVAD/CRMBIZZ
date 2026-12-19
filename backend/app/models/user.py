"""Platform user (Telegram account) with a role."""

from __future__ import annotations

import enum
import uuid

from sqlalchemy import BigInteger, Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, pg_enum


class UserRole(str, enum.Enum):
    """Access roles."""

    BUSINESS_OWNER = "business_owner"
    PARTNER = "partner"
    ADMIN = "admin"


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One Telegram account = one user = one role.

    ``business_id`` is set for business owners (their tenant).
    """

    __tablename__ = "users"

    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)
    role: Mapped[UserRole] = mapped_column(
        pg_enum(UserRole, "user_role"),
        default=UserRole.BUSINESS_OWNER,
        server_default=UserRole.BUSINESS_OWNER.value,
        nullable=False,
    )
    business_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="SET NULL"), index=True, nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    # True until the owner has received the onboarding guide from the bot (sent once, on the first /start).
    is_first_launch: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
