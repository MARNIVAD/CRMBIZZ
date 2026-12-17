"""Real referral figures from the database (replaces the mock values of GET /referrals/me).

Sources:
* registrations: businesses whose ``referred_by_id`` is the current business (set at sign-up from the code).
* paid_subscriptions: of those, the businesses with at least one invoice in status ``paid``.
* balance: the sum of ``commission_amount`` over the PAID invoices of those referred businesses.
  Commissions are written when an invoice becomes paid (see ``referral_commission``).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.business import Business
from app.models.invoice import Invoice, InvoiceStatus


@dataclass(frozen=True, slots=True)
class ReferralFigures:
    registrations: int
    paid_subscriptions: int
    balance: Decimal  # sum of commissions, two decimal places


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
    balance = Decimal(commissions) if commissions is not None else Decimal("0")

    return ReferralFigures(
        registrations=registrations,
        paid_subscriptions=paid_subscriptions,
        balance=balance.quantize(Decimal("0.01")),
    )
