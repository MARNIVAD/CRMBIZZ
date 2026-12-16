"""Retention trigger model."""

from __future__ import annotations

import enum
import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, pg_enum


class TriggerType(str, enum.Enum):
    """Kinds of automatic triggers."""

    DAYS_SINCE_VISIT = "days_since_visit"
    BIRTHDAY = "birthday"
    CUSTOM = "custom"


class Trigger(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Rule that sends ``message_template`` to clients when its condition is met."""

    __tablename__ = "triggers"

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    trigger_type: Mapped[TriggerType] = mapped_column(pg_enum(TriggerType, "trigger_type"), nullable=False)
    condition_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    message_template: Mapped[str] = mapped_column(Text, nullable=False)  # supports {first_name}
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
