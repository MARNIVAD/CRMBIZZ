"""Schemas of the promo-code redemption endpoint."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

PROMO_CODE_LENGTH = 4


class RedeemRequest(BaseModel):
    """The code a client shows (``A7X2``): case-insensitive, surrounding spaces ignored."""

    model_config = ConfigDict(str_strip_whitespace=True)

    promo_code: str = Field(min_length=PROMO_CODE_LENGTH, max_length=PROMO_CODE_LENGTH)

    @field_validator("promo_code")
    @classmethod
    def _upper(cls, value: str) -> str:
        """Codes are stored upper-case."""
        return value.upper()


class RedeemResponse(BaseModel):
    """The redemption that was just recorded."""

    success: bool = True
    client_name: str
    campaign_name: str
    redeemed_at: datetime
