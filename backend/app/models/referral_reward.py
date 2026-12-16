"""Referral reward model."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, pg_enum


class RewardType(str, enum.Enum):
    """How ``reward_value`` is interpreted."""

    PERCENTAGE = "percentage"
    FIXED = "fixed"


class RewardStatus(str, enum.Enum):
    """Reward lifecycle."""

    PENDING = "pending"
    PAID = "paid"
    EXPIRED = "expired"


class ReferralReward(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Reward granted to ``referrer`` for bringing ``referred`` (one reward per referred business)."""

    __tablename__ = "referral_rewards"

    referrer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    referred_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    reward_type: Mapped[RewardType] = mapped_column(pg_enum(RewardType, "reward_type"), nullable=False)
    reward_value: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[RewardStatus] = mapped_column(
        pg_enum(RewardStatus, "reward_status"),
        default=RewardStatus.PENDING,
        server_default=RewardStatus.PENDING.value,
        nullable=False,
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
