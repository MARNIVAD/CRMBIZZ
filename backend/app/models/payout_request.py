"""Payout of referral commission to a reseller (the platform admin approves it)."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, pg_enum


class PayoutStatus(str, enum.Enum):
    """Payout lifecycle. ``approved`` and ``completed`` reduce the reseller's balance; ``pending`` does not."""

    PENDING = "pending"
    APPROVED = "approved"
    COMPLETED = "completed"


class PayoutRequest(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Amount of referral commission paid out to a reseller by the platform admin."""

    __tablename__ = "payout_requests"

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[PayoutStatus] = mapped_column(
        pg_enum(PayoutStatus, "payout_status"),
        default=PayoutStatus.PENDING,
        server_default=PayoutStatus.PENDING.value,
        nullable=False,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
