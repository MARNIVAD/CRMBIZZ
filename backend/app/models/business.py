"""Business (tenant) model."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import (
    Base,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    new_token,
    pg_enum,
)

if TYPE_CHECKING:
    from app.models.client import Client


class Tariff(str, enum.Enum):
    """Subscription plans."""

    FREE = "free"
    START = "start"
    BUSINESS = "business"


class Business(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A tenant: one business owner (Telegram user) with their clients, triggers, etc."""

    __tablename__ = "businesses"

    owner_telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    timezone: Mapped[str] = mapped_column(String(50), default="UTC", server_default="UTC", nullable=False)
    tariff: Mapped[Tariff] = mapped_column(
        pg_enum(Tariff, "tariff"), default=Tariff.FREE, server_default=Tariff.FREE.value, nullable=False
    )
    tariff_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    referral_code: Mapped[str | None] = mapped_column(String(20), unique=True, index=True, nullable=True)
    # Public token embedded in the business's QR code; clients register through it (POST /qr/register).
    qr_token: Mapped[str] = mapped_column(String(64), unique=True, index=True, default=new_token, nullable=False)
    referred_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="SET NULL"), index=True, nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    # --- Partner program (the business' referral_code is its partner promo code) -------------------------------
    # A business that may act as a partner (earns a commission on the businesses it referred).
    is_partner: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    # A leader earns the higher rate (30% instead of 20%). Assigned manually by the platform admin.
    is_leader: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    # When the business was attached to its partner (set from the referral code). Commissions run 12 months from here.
    referred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The 10% client discount lasts until this moment (3 months after the promo was first applied). Applied once.
    discount_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    clients: Mapped[list[Client]] = relationship(back_populates="business", passive_deletes=True)
