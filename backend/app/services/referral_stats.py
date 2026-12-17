"""Real referral figures from the database (replaces the mock values of GET /referrals/me).

Sources:
* registrations: businesses whose ``referred_by_id`` is the current business (set at sign-up from the code).
* paid_subscriptions: of those, the businesses with at least one invoice in status ``paid``.
* balance: NOT computed from money yet (no commission amount is stored anywhere); a flat stub, see TODO.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.business import Business
from app.models.invoice import Invoice, InvoiceStatus

# TODO: заменить на реальный расчёт из таблицы платежей, когда она будет готова (нужна сумма комиссии).
BALANCE_PER_PAID_SUBSCRIPTION = 500


@dataclass(frozen=True, slots=True)
class ReferralFigures:
    registrations: int
    paid_subscriptions: int
    balance: int


async def referral_figures(db: AsyncSession, business_id: uuid.UUID) -> ReferralFigures:
    """Registrations and paid subscriptions of the businesses this business referred."""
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

    return ReferralFigures(
        registrations=registrations,
        paid_subscriptions=paid_subscriptions,
        balance=paid_subscriptions * BALANCE_PER_PAID_SUBSCRIPTION,  # TODO: см. выше, заглушка
    )
