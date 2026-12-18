"""Referral commission: the share of a paid invoice owed to the business that referred the payer.

The percent is the same one ``accrue_referral_reward`` uses (``settings.REFERRAL_REWARD_PERCENT``), so
there is a single source of truth for it. Called once, when an invoice becomes ``paid``.

Model 2 (fixed 12 months): commissions are owed only for the first ``COMMISSION_PERIOD_MONTHS`` months
after the referred business registered. Later paid invoices get no commission.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.base import utcnow
from app.models.business import Business
from app.models.invoice import Invoice

logger = logging.getLogger(__name__)

_CENT = Decimal("0.01")

# Commission period: this many months counted from the referred business' registration (businesses.created_at).
COMMISSION_PERIOD_MONTHS = 12
_DAYS_PER_MONTH = 30


def commission_for(amount: Decimal, percent: float) -> Decimal:
    """``amount * percent / 100`` rounded to kopecks (half-up)."""
    return (amount * Decimal(str(percent)) / Decimal(100)).quantize(_CENT, rounding=ROUND_HALF_UP)


def months_since(registered_at: datetime, now: datetime) -> float:
    """Months elapsed from ``registered_at`` to ``now``, a month being 30 days."""
    return (now - registered_at).total_seconds() / 86400 / _DAYS_PER_MONTH


async def calculate_and_save_commission(db: AsyncSession, invoice_id: uuid.UUID) -> Decimal | None:
    """Store the referrer's commission on a paid invoice. Returns it, or None if nothing is owed.

    Nothing happens when the paying business was not referred (``referred_by_id`` is NULL), when the
    referred business is more than ``COMMISSION_PERIOD_MONTHS`` months old at payment time, and the
    existing value is kept if the commission was already calculated (safe to call twice).
    """
    invoice = await db.get(Invoice, invoice_id)
    if invoice is None:
        return None

    if invoice.commission_amount is not None:
        return invoice.commission_amount

    referral_business = await db.get(Business, invoice.business_id)
    if referral_business is None or referral_business.referred_by_id is None:
        return None

    referrer = await db.get(Business, referral_business.referred_by_id)
    if referrer is None:
        return None

    # The payment moment is when the period is checked; paid_at is set just before this call.
    paid_at = invoice.paid_at or utcnow()
    months_passed = months_since(referral_business.created_at, paid_at)
    if months_passed > COMMISSION_PERIOD_MONTHS:
        logger.warning(
            f"Referral commission skipped: {months_passed:.1f} months passed for business {referral_business.id}"
        )
        return None

    # TODO: вынести процент в настройки бизнеса/тарифа; сейчас тот же процент, что и у начисления награды.
    percent = settings.REFERRAL_REWARD_PERCENT
    invoice.commission_amount = commission_for(invoice.amount, percent)
    await db.flush()
    return invoice.commission_amount
