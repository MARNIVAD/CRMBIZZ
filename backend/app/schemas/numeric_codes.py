"""Schemas of the 4-digit code endpoints (``PART-XXXX`` and ``KASSA-XXXX``).

The client types only the 4 digits. ``display`` is the value with its prefix, added by the server for the screen.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class KassaRedeemRequest(BaseModel):
    """The 4 digits a client shows ("1234", "12-34", "KASSA-1234" are all accepted, the rest is refused)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    code: str = Field(min_length=1, max_length=20)


class KassaRedeemResponse(BaseModel):
    success: bool = True
    code: str  # the 4 digits
    display: str  # "KASSA-1234"
    redeemed_at: str  # ISO 8601


class PartnerAttachRequest(BaseModel):
    """The partner's 4 digits typed at registration or on the discount screen."""

    model_config = ConfigDict(str_strip_whitespace=True)

    code: str = Field(min_length=1, max_length=20)


class PartnerAttachResponse(BaseModel):
    partner_display: str  # "PART-1234"
    discount_percent: float
    discount_months: int
    discount_ends_at: str
