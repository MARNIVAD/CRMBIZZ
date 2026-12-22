"""Schemas of the public QR registration endpoint."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.sanitize import SafeStr


class QrRegisterRequest(BaseModel):
    """A customer scanned the business QR code and opened the Mini App."""

    model_config = ConfigDict(str_strip_whitespace=True)

    qr_token: str = Field(min_length=1, max_length=64, description="Business qr_token from the QR code")
    telegram_id: int = Field(gt=0)
    first_name: SafeStr = Field(min_length=1, max_length=100)
    last_name: SafeStr | None = Field(default=None, max_length=100)

    @field_validator("last_name")
    @classmethod
    def _blank_last_name_is_missing(cls, value: str | None) -> str | None:
        """An empty last_name means "not provided" (so it never wipes the stored one)."""
        return value or None


class QrRegisterResponse(BaseModel):
    """Result of a QR registration."""

    model_config = ConfigDict(from_attributes=True)

    client_id: uuid.UUID
    is_new: bool
    business_name: str
    promo_code: str
