"""Client (end customer of a business) model."""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, pg_enum

if TYPE_CHECKING:
    from app.models.business import Business


class ClientStatus(str, enum.Enum):
    """Lifecycle status of a client."""

    ACTIVE = "active"
    CHURNED = "churned"
    VIP = "vip"


class ClientSource(str, enum.Enum):
    """How a client got into the system (stored as a plain string in ``clients.source``)."""

    MANUAL = "manual"
    QR_REGISTRATION = "qr_registration"
    CSV_IMPORT = "csv_import"


class Client(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A customer of a business. Phone is unique within a business (NULLs allowed)."""

    __tablename__ = "clients"
    __table_args__ = (
        UniqueConstraint("business_id", "phone", name="uq_clients_business_id_phone"),
        # One client per Telegram account inside a business (clients without telegram_id are exempt).
        Index(
            "uq_clients_business_id_telegram_id",
            "business_id",
            "telegram_id",
            unique=True,
            postgresql_where=text("telegram_id IS NOT NULL"),
        ),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    telegram_username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, index=True, nullable=True)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_visit: Mapped[date | None] = mapped_column(Date, nullable=True)
    birthday: Mapped[date | None] = mapped_column(Date, nullable=True)
    qr_token: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    promo_code: Mapped[str] = mapped_column(String(16), unique=True, index=True, nullable=False)
    source: Mapped[str] = mapped_column(
        String(30),
        default=ClientSource.MANUAL.value,
        server_default=ClientSource.MANUAL.value,
        nullable=False,
    )
    status: Mapped[ClientStatus] = mapped_column(
        pg_enum(ClientStatus, "client_status"),
        default=ClientStatus.ACTIVE,
        server_default=ClientStatus.ACTIVE.value,
        nullable=False,
    )

    # Activity tracking (quota): a client counts toward the tariff limit only while active (see client_quota).
    last_activity_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=func.now(), server_default=func.now(), nullable=True
    )
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    # Undeliverable messages to this client; from 3 on the client no longer counts as active.
    bounce_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)

    business: Mapped[Business] = relationship(back_populates="clients")
