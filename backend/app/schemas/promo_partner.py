"""Partner promo-code validation: the client's 10% discount for the first 3 months."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class PartnerPromoValidate(BaseModel):
    """A client enters a partner's promo code (the partner's referral code) at activation."""

    model_config = ConfigDict(str_strip_whitespace=True)

    promo_code: str = Field(min_length=1, max_length=40, description="The partner's promo code")


class PartnerPromoResult(BaseModel):
    """The discount the code grants: a share of the tariff price for a number of months."""

    discount_percent: float
    discount_months: int
    discount_ends_at: str  # ISO 8601, when the discount stops applying
