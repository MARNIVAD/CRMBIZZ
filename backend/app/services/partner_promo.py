"""Partner promo code: attach the business to the partner and grant the 10% discount for 3 months, once.

The promo code is the partner's ``referral_code`` (unique, set once by the owner). The business is the one of the
caller (never a body field), so a discount cannot be granted to someone else's business.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import InvalidPartnerPromo, PartnerPromoAlreadyUsed
from app.models.base import utcnow
from app.models.business import Business
from app.services.referral_commission import DISCOUNT_MONTHS

_DAYS_PER_MONTH = 30


def discount_window(now: datetime) -> datetime:
    """End of the discount window: ``DISCOUNT_MONTHS`` months (30 days each) from ``now``."""
    return now + timedelta(days=DISCOUNT_MONTHS * _DAYS_PER_MONTH)


async def apply_partner_promo(db: AsyncSession, business: Business, promo_code: str) -> Business:
    """Validate the partner's promo code for ``business`` and, if valid, grant the discount and attach the partner.

    Raises:
        InvalidPartnerPromo: no such code, or the partner business is inactive.
        PartnerPromoAlreadyUsed: this business already used a discount (``discount_ends_at`` was ever set).
    """
    # Lock the business row so two parallel validations cannot both grant the discount.
    locked = await db.scalar(select(Business).where(Business.id == business.id).with_for_update())
    if locked is None:
        raise InvalidPartnerPromo()
    if locked.discount_ends_at is not None:
        raise PartnerPromoAlreadyUsed()

    partner = await db.scalar(select(Business).where(Business.referral_code == promo_code.strip().upper()))
    if partner is None or not partner.is_active:
        raise InvalidPartnerPromo()
    if partner.id == locked.id:
        raise InvalidPartnerPromo()  # a business cannot be its own partner

    now = utcnow()
    # Attach the business to the partner once; an existing attachment (made at sign-up) is never overwritten.
    if locked.referred_by_id is None:
        locked.referred_by_id = partner.id
        locked.referred_at = now
    locked.discount_ends_at = discount_window(now)
    await db.flush()
    return locked

