"""Client schemas."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.client import ClientStatus
from app.services.sanitize import SafeStr

_PHONE_RE = re.compile(r"^\+?\d{6,19}$")


def _normalize_phone(value: str | None) -> str | None:
    """Strip spaces/dashes/brackets; validate digits-only (optional leading +)."""
    if value is None:
        return None
    cleaned = re.sub(r"[\s\-()]", "", value)
    if not cleaned:
        return None
    if not _PHONE_RE.match(cleaned):
        raise ValueError("Invalid phone number")
    return cleaned


class ClientCreate(BaseModel):
    """Payload for creating a client (``business_id`` comes from the auth context)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    first_name: SafeStr = Field(min_length=1, max_length=100)
    last_name: SafeStr | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=20)
    telegram_username: SafeStr | None = Field(default=None, max_length=100)
    telegram_id: int | None = None
    last_visit: date | None = None
    birthday: date | None = None
    status: ClientStatus = ClientStatus.ACTIVE

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str | None) -> str | None:
        return _normalize_phone(value)


class ClientUpdate(BaseModel):
    """Partial update of a client."""

    model_config = ConfigDict(str_strip_whitespace=True)

    first_name: SafeStr | None = Field(default=None, min_length=1, max_length=100)
    last_name: SafeStr | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=20)
    telegram_username: SafeStr | None = Field(default=None, max_length=100)
    telegram_id: int | None = None
    last_visit: date | None = None
    birthday: date | None = None
    status: ClientStatus | None = None

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str | None) -> str | None:
        return _normalize_phone(value)


class ClientResponse(BaseModel):
    """Client as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    phone: str | None
    telegram_username: str | None
    telegram_id: int | None
    first_name: str
    last_name: str | None
    last_visit: date | None
    birthday: date | None
    qr_token: str
    promo_code: str
    source: str
    status: ClientStatus
    created_at: datetime
    updated_at: datetime
