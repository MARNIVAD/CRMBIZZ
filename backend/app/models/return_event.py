"""Return event: a client came back and paid after our retention effort (ROI tracking)."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, pg_enum, utcnow


class ReturnSource(str, enum.Enum):
    """How the return was recorded."""

    MANUAL = "manual"  # confirmed by the business owner in the app
    CSV_UPLOAD = "csv_upload"  # matched from an uploaded sales CSV


class ReturnEvent(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One confirmed return (a paid visit) of a client.

    Attributes:
        message_log_id: the message that (probably) brought the client back, if known.
        check_amount: the paid bill, strictly positive.
        promo_code_used: promo code presented by the client (manual confirmation only).
        confirmed_by_admin: Telegram id of the user who recorded it.
        returned_at: when the visit/sale happened (CSV row date, or "now" for manual
            confirmations). ROI periods are computed from it, not from ``created_at``
            (= when the row was inserted, e.g. when the CSV was uploaded).
    """

    __tablename__ = "return_events"
    __table_args__ = (CheckConstraint("check_amount > 0", name="check_amount_positive"),)

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    client_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), index=True, nullable=False
    )
    message_log_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("message_logs.id", ondelete="SET NULL"), index=True, nullable=True
    )
    check_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    promo_code_used: Mapped[str | None] = mapped_column(String(20), index=True, nullable=True)
    confirmed_by_admin: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    source: Mapped[ReturnSource] = mapped_column(pg_enum(ReturnSource, "return_source"), nullable=False)
    returned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), index=True, nullable=False
    )
