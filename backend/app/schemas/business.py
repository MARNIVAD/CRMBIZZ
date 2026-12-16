"""Business schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.business import Tariff


def _validate_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise ValueError(f"Unknown timezone: {value}") from exc
    return value


class BusinessCreate(BaseModel):
    """Payload for creating a business.

    ``owner_telegram_id`` is a stub until Telegram auth is wired in; later it
    will come from the validated initData and be removed from the body.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    owner_telegram_id: int | None = Field(
        default=None, gt=0, description="Used only when AUTH_STUB_ENABLED and no Telegram auth header is sent"
    )
    name: str = Field(min_length=1, max_length=100)
    timezone: str = Field(default="UTC", max_length=50)
    referral_code: str | None = Field(
        default=None, max_length=20, description="Referral code of the inviting business"
    )

    @field_validator("timezone")
    @classmethod
    def _tz(cls, value: str) -> str:
        return _validate_timezone(value)


class BusinessUpdate(BaseModel):
    """Partial update of a business."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=100)
    timezone: str | None = Field(default=None, max_length=50)

    @field_validator("timezone")
    @classmethod
    def _tz(cls, value: str | None) -> str | None:
        return None if value is None else _validate_timezone(value)


class BusinessResponse(BaseModel):
    """Business as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_telegram_id: int
    name: str
    timezone: str
    tariff: Tariff
    tariff_expires_at: datetime | None
    referral_code: str | None
    qr_token: str
    referred_by_id: uuid.UUID | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
