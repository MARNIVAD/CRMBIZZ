"""Click tracking: one row per visit to a business' referral link or QR code (anonymous, public endpoint)."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin, pg_enum, utcnow


class ClickSource(str, enum.Enum):
    """Where the visit came from."""

    LINK = "link"  # the Telegram deep link
    QR = "qr"  # the QR code


class ClickTracking(UUIDPrimaryKeyMixin, Base):
    """One visit (click) to a business' referral link or QR code."""

    __tablename__ = "click_tracking"

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source: Mapped[ClickSource] = mapped_column(pg_enum(ClickSource, "click_source"), nullable=False)
    clicked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default="now()", nullable=False, index=True
    )
