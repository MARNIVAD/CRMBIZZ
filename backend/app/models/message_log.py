"""Message delivery log model."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin, pg_enum, utcnow


class SourceType(str, enum.Enum):
    """What produced the message."""

    TRIGGER = "trigger"
    CAMPAIGN = "campaign"
    MANUAL = "manual"


class MessageStatus(str, enum.Enum):
    """Delivery state."""

    PENDING = "pending"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    BLOCKED = "blocked"


class MessageLog(UUIDPrimaryKeyMixin, Base):
    """One outgoing message to one client.

    Campaign messages carry a 4-character ``promo_code`` that the client shows to be redeemed
    (``POST /promos/redeem``). Codes are unique per business (not globally: 4 characters are too few
    for that); the owner redeems within their own business, so the pair is unambiguous.
    """

    __tablename__ = "message_logs"
    __table_args__ = (
        Index(
            "uq_message_logs_business_id_promo_code",
            "business_id",
            "promo_code",
            unique=True,
            postgresql_where=text("promo_code IS NOT NULL"),
        ),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    client_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("clients.id", ondelete="SET NULL"), index=True, nullable=True
    )
    source_type: Mapped[SourceType] = mapped_column(pg_enum(SourceType, "message_source_type"), nullable=False)
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True, nullable=True)
    telegram_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    status: Mapped[MessageStatus] = mapped_column(
        pg_enum(MessageStatus, "message_status"),
        default=MessageStatus.PENDING,
        server_default=MessageStatus.PENDING.value,
        nullable=False,
    )
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    promo_code: Mapped[str | None] = mapped_column(String(4), nullable=True)
    is_redeemed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    redeemed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
