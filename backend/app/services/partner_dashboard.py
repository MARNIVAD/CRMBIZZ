"""Partner dashboard figures and transaction list, built on the existing referral ledger.

Commissions live on ``Invoice.commission_amount`` (written when an invoice becomes paid). The partner's earnings,
balance and referral count come from ``referral_stats.referral_figures``, the same numbers the referral screen
already shows, so the two never disagree.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.business import Business
from app.models.invoice import Invoice, InvoiceStatus
from app.services import referral_stats
from app.services.referral_commission import partner_rate


@dataclass(frozen=True, slots=True)
class PartnerStats:
    total_earned: Decimal  # all commissions ever accrued
    pending_payout: Decimal  # accrued and not yet paid out (the balance)
    total_referred_clients: int
    my_rate: float  # 20.0 or 30.0


async def partner_stats(db: AsyncSession, business: Business) -> PartnerStats:
    figures = await referral_stats.referral_figures(db, business.id)
    return PartnerStats(
        total_earned=figures.earned,
        pending_payout=figures.balance,
        total_referred_clients=figures.registrations,
        my_rate=partner_rate(business.is_leader),
    )


@dataclass(frozen=True, slots=True)
class PartnerTransaction:
    invoice_id: uuid.UUID
    client_business_id: uuid.UUID
    client_name: str
    paid_at_iso: str | None
    sale_amount: Decimal  # what the client actually paid (after any discount)
    commission_amount: Decimal


async def partner_transactions(
    db: AsyncSession, business: Business, *, limit: int, offset: int
) -> tuple[list[PartnerTransaction], int]:
    """Paid invoices of the businesses this partner referred, with the commission on each. Newest first."""
    referred = select(Business.id).where(Business.referred_by_id == business.id)
    base = select(Invoice, Business.name).join(Business, Business.id == Invoice.business_id).where(
        Invoice.business_id.in_(referred),
        Invoice.status == InvoiceStatus.PAID,
        Invoice.commission_amount.is_not(None),
    )
    total = int(await db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    rows = await db.execute(base.order_by(Invoice.paid_at.desc(), Invoice.id).limit(limit).offset(offset))
    items = [
        PartnerTransaction(
            invoice_id=invoice.id,
            client_business_id=invoice.business_id,
            client_name=name,
            paid_at_iso=invoice.paid_at.isoformat() if invoice.paid_at else None,
            sale_amount=invoice.amount,
            commission_amount=invoice.commission_amount or Decimal(0),
        )
        for invoice, name in rows.all()
    ]
    return items, total
