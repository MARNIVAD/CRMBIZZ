"""Referral commission: the share of a paid invoice owed to the business that referred the payer.

The percent is the same one ``accrue_referral_reward`` uses (``settings.REFERRAL_REWARD_PERCENT``), so
there is a single source of truth for it. Called once, when an invoice becomes ``paid``.
"""

from __future__ import annotations

import uuid
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.business import Business
from app.models.invoice import Invoice

_CENT = Decimal("0.01")


def commission_for(amount: Decimal, percent: float) -> Decimal:
    """``amount * percent / 100`` rounded to kopecks (half-up)."""
    return (amount * Decimal(str(percent)) / Decimal(100)).quantize(_CENT, rounding=ROUND_HALF_UP)


async def calculate_and_save_commission(db: AsyncSession, invoice_id: uuid.UUID) -> Decimal | None:
    """Store the referrer's commission on a paid invoice. Returns it, or None if nothing is owed.

    Nothing happens when the paying business was not referred (``referred_by_id`` is NULL), and the
    existing value is kept if the commission was already calculated (safe to call twice).
    """
    invoice = await db.get(Invoice, invoice_id)
    if invoice is None:
        return None

    if invoice.commission_amount is not None:
        return invoice.commission_amount

    payer = await db.get(Business, invoice.business_id)
    if payer is None or payer.referred_by_id is None:
        return None

    referrer = await db.get(Business, payer.referred_by_id)
    if referrer is None:
        return None

    # TODO: вынести процент в настройки бизнеса/тарифа; сейчас тот же процент, что и у начисления награды.
    percent = settings.REFERRAL_REWARD_PERCENT
    invoice.commission_amount = commission_for(invoice.amount, percent)
    await db.flush()
    return invoice.commission_amount
