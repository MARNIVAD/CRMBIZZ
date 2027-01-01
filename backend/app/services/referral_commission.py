"""Referral commission: the share of a paid invoice owed to the partner that referred the payer.

Rules (single source of truth, all in this module):

* base rate: ``REFERRAL_REWARD_PERCENT`` (20%) of the amount the client actually pays;
* leader rate: ``LEADER_REWARD_PERCENT`` (30%) when the partner business has ``is_leader``;
* client discount: a client who came by a partner's promo code pays 90% of the tariff for the first
  ``DISCOUNT_MONTHS`` months (``discount_ends_at``). The commission is computed on the amount AFTER the discount;
* period: commission is owed for ``COMMISSION_PERIOD_MONTHS`` months counted from ``referred_at``
  (the moment the business was attached to the partner). Later invoices earn nothing.

Called once, when an invoice becomes ``paid`` (``billing_service.verify_invoice``).
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.base import utcnow
from app.models.business import Business
from app.models.invoice import Invoice, InvoiceStatus

logger = logging.getLogger(__name__)

_CENT = Decimal("0.01")

# Commission period: this many months counted from the moment the business was attached to the partner.
COMMISSION_PERIOD_MONTHS = 12
# MVP rule: a partner is paid for at most this many commission accruals per business (the "12 payments" cap).
# The 13th and later paid invoices of the same business earn 0. Counted on invoices, not on payout requests.
MAX_COMMISSIONS_PER_BUSINESS = 12
_DAYS_PER_MONTH = 30
# Partner rates (percent of the amount the client actually pays).
LEADER_REWARD_PERCENT = 30.0
# Client discount for a promo-code referral: this share of the tariff, for this many months.
CLIENT_DISCOUNT_PERCENT = 10.0
DISCOUNT_MONTHS = 3


def commission_for(amount: Decimal, percent: float) -> Decimal:
    """``amount * percent / 100`` rounded to kopecks (half-up)."""
    return (amount * Decimal(str(percent)) / Decimal(100)).quantize(_CENT, rounding=ROUND_HALF_UP)


def partner_rate(is_leader: bool) -> float:
    """Percent a partner earns: the leader rate for a leader, the base rate otherwise."""
    return LEADER_REWARD_PERCENT if is_leader else settings.REFERRAL_REWARD_PERCENT


def amount_actually_paid(tariff_amount: Decimal, discount_ends_at: datetime | None, paid_at: datetime) -> Decimal:
    """What the client really paid: the tariff price, minus the 10% discount while the discount window is open.

    The commission is computed on this amount, so the partner shares the discount's effect.
    """
    if discount_ends_at is not None and discount_ends_at > paid_at:
        factor = Decimal(str((100.0 - CLIENT_DISCOUNT_PERCENT) / 100.0))
        return (tariff_amount * factor).quantize(_CENT, rounding=ROUND_HALF_UP)
    return tariff_amount


def months_since(registered_at: datetime, now: datetime) -> float:
    """Months elapsed from ``registered_at`` to ``now``, a month being 30 days."""
    return (now - registered_at).total_seconds() / 86400 / _DAYS_PER_MONTH


async def commissions_accrued(db: AsyncSession, partner_id: uuid.UUID, business_id: uuid.UUID) -> int:
    """How many paid invoices of ``business_id`` already carry a commission for ``partner_id``.

    This is the (partner, business) pair the 12-payment cap counts. Only invoices that already have
    ``commission_amount`` set are counted, so the current invoice (not yet calculated) is not included.
    """
    # The business is attached to one partner (``referred_by_id``), so the pair is: this business, while it is
    # attached to this partner. Once it is attached elsewhere the count for this partner is no longer its own.
    count = await db.scalar(
        select(func.count(Invoice.id))
        .join(Business, Business.id == Invoice.business_id)
        .where(
            Invoice.business_id == business_id,
            Business.referred_by_id == partner_id,
            Invoice.status == InvoiceStatus.PAID,
            Invoice.commission_amount.is_not(None),
        )
    )
    return int(count or 0)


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
    # The 12-month period runs from the moment the business was attached to the partner.
    attached_at = referral_business.referred_at or referral_business.created_at
    months_passed = months_since(attached_at, paid_at)
    if months_passed > COMMISSION_PERIOD_MONTHS:
        logger.warning(
            f"Referral commission skipped: {months_passed:.1f} months passed for business {referral_business.id}"
        )
        return None

    # 12-payment cap: the 13th and later paid invoices of this business earn nothing for the partner.
    if await commissions_accrued(db, referrer.id, referral_business.id) >= MAX_COMMISSIONS_PER_BUSINESS:
        invoice.commission_amount = Decimal("0.00")
        await db.flush()
        return invoice.commission_amount

    paid_amount = amount_actually_paid(invoice.amount, referral_business.discount_ends_at, paid_at)
    invoice.commission_amount = commission_for(paid_amount, partner_rate(referrer.is_leader))
    await db.flush()
    return invoice.commission_amount
