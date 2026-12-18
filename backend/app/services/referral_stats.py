"""Real referral figures from the database (replaces the mock values of GET /referrals/me).

Sources:
* registrations: businesses whose ``referred_by_id`` is the current business (set at sign-up from the code).
* paid_subscriptions: of those, the businesses with at least one invoice in status ``paid``.
* earned: the sum of ``commission_amount`` over the PAID invoices of those referred businesses.
  Commissions are written when an invoice becomes paid (see ``referral_commission``).
* balance: earned minus every payout that is ``approved`` or ``completed`` (see ``admin_panel_service``).
  This is the single definition of the balance, used by GET /referrals/me and the admin panel alike.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import utcnow
from app.models.business import Business
from app.models.invoice import Invoice, InvoiceStatus
from app.models.payout_request import PayoutRequest, PayoutStatus
from app.services.referral_commission import COMMISSION_PERIOD_MONTHS, months_since


@dataclass(frozen=True, slots=True)
class ReferralFigures:
    registrations: int
    paid_subscriptions: int
    earned: Decimal  # sum of commissions, two decimal places
    balance: Decimal  # earned minus approved/completed payouts


@dataclass(frozen=True, slots=True)
class ReferredPeriod:
    business_id: uuid.UUID
    registered_at: datetime
    # Whole months of commission left for this referral. <= 0 means no commission is paid any more.
    months_remaining: int


def months_remaining(registered_at: datetime, now: datetime) -> int:
    """Months left in the commission period, rounded up so a partial month still counts."""
    return math.ceil(COMMISSION_PERIOD_MONTHS - months_since(registered_at, now))


async def referred_periods(db: AsyncSession, business_id: uuid.UUID, now: datetime | None = None) -> list[ReferredPeriod]:
    """Each business referred by ``business_id``, with the months left in its commission period."""
    now = now or utcnow()
    rows = await db.execute(
        select(Business.id, Business.created_at)
        .where(Business.referred_by_id == business_id)
        .order_by(Business.created_at)
    )
    return [
        ReferredPeriod(business_id=row_id, registered_at=created_at, months_remaining=months_remaining(created_at, now))
        for row_id, created_at in rows.all()
    ]


async def referral_figures(db: AsyncSession, business_id: uuid.UUID) -> ReferralFigures:
    """Registrations, paid subscriptions and the referral balance (sum of commissions) of a business."""
    referred = select(Business.id).where(Business.referred_by_id == business_id)

    registrations = int(await db.scalar(select(func.count()).select_from(referred.subquery())) or 0)

    paid_subscriptions = int(
        await db.scalar(
            select(func.count(func.distinct(Invoice.business_id))).where(
                Invoice.business_id.in_(referred),
                Invoice.status == InvoiceStatus.PAID,
            )
        )
        or 0
    )

    commissions = await db.scalar(
        select(func.sum(Invoice.commission_amount)).where(
            Invoice.business_id.in_(referred),
            Invoice.status == InvoiceStatus.PAID,
            Invoice.commission_amount.is_not(None),
        )
    )
    earned = Decimal(commissions) if commissions is not None else Decimal("0")

    paid_out = await db.scalar(
        select(func.sum(PayoutRequest.amount)).where(
            PayoutRequest.business_id == business_id,
            PayoutRequest.status.in_((PayoutStatus.APPROVED, PayoutStatus.COMPLETED)),
        )
    )
    balance = earned - (Decimal(paid_out) if paid_out is not None else Decimal("0"))

    return ReferralFigures(
        registrations=registrations,
        paid_subscriptions=paid_subscriptions,
        earned=earned.quantize(Decimal("0.01")),
        balance=balance.quantize(Decimal("0.01")),
    )
