"""Partner promo code: attach the business to the partner and grant the 10% discount for 3 months, once.

The promo code is the partner's ``referral_code`` (unique, set once by the owner). The business is the one of the
caller (never a body field), so a discount cannot be granted to someone else's business.
"""

from __future__ import annotations

import uuid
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


def _grant_partner_discount(locked: Business, partner: Business, now: datetime) -> Business:
    """The one place the partner attachment and the discount are written (both entry points call it).

    The attachment is set once: an existing partner (made at sign-up) is never overwritten. The discount window starts
    at ``now`` (MVP rule: 3 calendar months from applying the partner code; no 30-day/year cycles yet).
    """
    if locked.referred_by_id is None:
        locked.referred_by_id = partner.id
        locked.referred_at = now
    locked.discount_ends_at = discount_window(now)
    return locked


async def _lock_business(db: AsyncSession, business: Business) -> Business:
    """Lock the business row so two parallel applications cannot both grant the discount."""
    locked = await db.scalar(select(Business).where(Business.id == business.id).with_for_update())
    if locked is None:
        raise InvalidPartnerPromo()
    if locked.discount_ends_at is not None:
        raise PartnerPromoAlreadyUsed()
    return locked


def _check_partner(partner: Business | None, locked: Business) -> Business:
    """A partner must exist, be active, and not be the business itself."""
    if partner is None or not partner.is_active or partner.id == locked.id:
        raise InvalidPartnerPromo()
    return partner


async def apply_partner_promo(db: AsyncSession, business: Business, promo_code: str) -> Business:
    """Validate the partner's promo code (``referral_code``) for ``business`` and grant the discount and attachment.

    Raises:
        InvalidPartnerPromo: no such code, or the partner business is inactive.
        PartnerPromoAlreadyUsed: this business already used a discount (``discount_ends_at`` was ever set).
    """
    locked = await _lock_business(db, business)
    partner = await db.scalar(select(Business).where(Business.referral_code == promo_code.strip().upper()))
    _check_partner(partner, locked)
    return await _finish(db, locked, partner)


async def attach_partner_by_id(db: AsyncSession, business: Business, partner_id: uuid.UUID) -> Business:
    """The same rules as ``apply_partner_promo``, with the partner given by id (used by PART-XXXX codes)."""
    locked = await _lock_business(db, business)
    partner = await db.get(Business, partner_id)
    _check_partner(partner, locked)
    return await _finish(db, locked, partner)


async def _finish(db: AsyncSession, locked: Business, partner: Business) -> Business:
    _grant_partner_discount(locked, partner, utcnow())
    await db.flush()
    return locked
