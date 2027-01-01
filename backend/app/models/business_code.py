"""Business-scoped 4-digit codes: ``PART-XXXX`` for a partner business, ``KASSA-XXXX`` for a client at the till.

Kept in its own table so the existing codes (``businesses.referral_code``, ``clients.promo_code``) are not touched.
A ``partner`` code is globally unique (a new business types it to attach to the partner). A ``kassa`` code is unique
inside its business only, so ``PART-1234`` and ``KASSA-1234`` never collide: the type is part of every key.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin, utcnow


class BusinessCode(UUIDPrimaryKeyMixin, Base):
    """One 4-digit code. ``code_type`` is ``partner`` or ``kassa`` (plain text, checked by a constraint).

    Attributes:
        business_id: the business that owns the code (for ``partner``: the partner business itself).
        code_type: ``partner`` or ``kassa``.
        code: exactly 4 digits, stored as text so the leading zeros survive (``0042``).
        redeemed_at: for ``kassa`` only: when the code was redeemed (NULL = not yet). Redemption is one-shot.
    """

    __tablename__ = "business_codes"
    __table_args__ = (
        CheckConstraint("code_type IN ('partner', 'kassa')", name="code_type_valid"),
        CheckConstraint("code ~ '^[0-9]{4}$'", name="code_is_4_digits"),
        # The composite key: a (business, type, code) triple is unique, so the two types never collide.
        Index("uq_business_codes_business_type_code", "business_id", "code_type", "code", unique=True),
        # A partner code is global: one partner business per PART-XXXX value across all businesses.
        Index(
            "uq_business_codes_partner_code",
            "code",
            unique=True,
            postgresql_where=text("code_type = 'partner'"),
        ),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    code_type: Mapped[str] = mapped_column(String(10), nullable=False)
    code: Mapped[str] = mapped_column(String(4), nullable=False)
    redeemed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
