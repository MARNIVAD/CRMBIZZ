"""Schema of the referral-program overview (GET /referrals/me)."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

REFERRAL_CODE_PATTERN = re.compile(r"^[A-Z0-9]{3,20}$")


class ReferralCodeClaim(BaseModel):
    """Body of PATCH /referrals/me: the code the owner wants to claim (once).

    Normalised before validation: trimmed and upper-cased, so "  marnivad " is accepted as MARNIVAD.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    referral_code: str = Field(min_length=1, max_length=40)

    @field_validator("referral_code")
    @classmethod
    def _normalise_and_check(cls, value: str) -> str:
        code = value.strip().upper()
        if not REFERRAL_CODE_PATTERN.match(code):
            raise ValueError("Промокод: только латинские буквы A-Z и цифры 0-9, длина от 3 до 20 символов")
        return code


class ReferralOverview(BaseModel):
    """What the referral screen shows.

    ``referral_code`` is the business's real code (falls back to a placeholder while the business has none).
    ``registrations`` and ``paid_subscriptions`` are counted from the database. ``balance`` is the sum of the
    referral commissions on paid invoices, in the business's currency, with kopecks.
    """

    referral_code: str
    # True only when the owner has really claimed a code. The placeholder above does not count.
    has_custom_code: bool
    balance: float
    registrations: int
    paid_subscriptions: int
