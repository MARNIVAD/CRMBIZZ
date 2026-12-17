"""Billing invoice model."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, pg_enum


class Provider(str, enum.Enum):
    """Supported payment providers (stored in ``invoices.provider`` as a plain string)."""

    TELEGRAM_STARS = "telegram_stars"
    CRYPTOMUS = "cryptomus"
    BANK_TRANSFER_SBER = "bank_transfer_sber"
    BANK_TRANSFER_VIETNAM = "bank_transfer_vietnam"


class InvoiceStatus(str, enum.Enum):
    """Invoice lifecycle."""

    PENDING = "pending"
    AWAITING_VERIFICATION = "awaiting_verification"
    PAID = "paid"
    FAILED = "failed"
    REFUNDED = "refunded"
    REJECTED = "rejected"
    MANUAL_REVIEW = "manual_review"


class Invoice(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Payment request for a tariff upgrade."""

    __tablename__ = "invoices"

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    provider: Mapped[str] = mapped_column(String(30), nullable=False)  # "bank_transfer_vietnam" is 21 chars
    provider_invoice_id: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    tariff: Mapped[str] = mapped_column(String(20), nullable=False)  # tariff being purchased
    period_days: Mapped[int] = mapped_column(default=30, server_default="30", nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[InvoiceStatus] = mapped_column(
        pg_enum(InvoiceStatus, "invoice_status"),
        default=InvoiceStatus.PENDING,
        server_default=InvoiceStatus.PENDING.value,
        index=True,
        nullable=False,
    )
    payment_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    qr_code_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    qr_image_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    screenshot_file_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    verified_by_admin: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # idempotency guard
    # Referral commission owed to the referrer for this paid invoice (amount * percent). NULL for invoices that
    # were paid before commissions existed, and for businesses that were not referred.
    commission_amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True, default=None)
