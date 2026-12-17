"""Platform-admin panel: overview, reseller balances and payouts.

Balance: defined once in ``referral_stats`` (earned commission minus approved/completed payouts). A ``pending``
payout does not reduce the balance until the admin approves it. This module only reads it and writes payouts.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessNotFound, InsufficientBalance
from app.models.base import utcnow
from app.models.business import Business, Tariff
from app.models.invoice import Invoice, InvoiceStatus
from app.models.payout_request import PayoutRequest, PayoutStatus
from app.schemas.admin_panel import AdminBusiness, AdminOverview, ResellerRow, SubscriptionStatus
from app.services.referral_stats import referral_figures

_CENT = Decimal("0.01")


def _money(value: Decimal) -> float:
    return float(value.quantize(_CENT))


async def available_balance(db: AsyncSession, business_id: uuid.UUID) -> Decimal:
    """Commission earned minus payouts already approved or completed (defined in referral_stats)."""
    return (await referral_figures(db, business_id)).balance


async def _resellers(db: AsyncSession) -> list[Business]:
    result = await db.scalars(
        select(Business).where(Business.referral_code.is_not(None)).order_by(Business.name)
    )
    return list(result)


async def overview(db: AsyncSession) -> AdminOverview:
    total_businesses = int(await db.scalar(select(func.count(Business.id))) or 0)
    resellers = await _resellers(db)
    total_revenue = await db.scalar(select(func.sum(Invoice.amount)).where(Invoice.status == InvoiceStatus.PAID))

    pending = Decimal("0")
    for reseller in resellers:
        pending += await available_balance(db, reseller.id)

    return AdminOverview(
        total_businesses=total_businesses,
        total_resellers=len(resellers),
        total_revenue=_money(Decimal(total_revenue) if total_revenue is not None else Decimal("0")),
        pending_payouts=_money(pending),
    )


async def list_resellers(db: AsyncSession) -> list[ResellerRow]:
    rows: list[ResellerRow] = []
    for reseller in await _resellers(db):
        figures = await referral_figures(db, reseller.id)
        rows.append(
            ResellerRow(
                telegram_id=reseller.owner_telegram_id,
                business_name=reseller.name,
                referral_code=reseller.referral_code or "",
                registrations=figures.registrations,
                paid_subscriptions=figures.paid_subscriptions,
                balance=_money(figures.balance),
            )
        )
    return rows


async def create_payout(db: AsyncSession, telegram_id: int, amount: Decimal) -> tuple[PayoutRequest, Decimal]:
    """Approve a payout of ``amount`` to the reseller with this Telegram id. Returns (payout, new balance).

    The business row is locked (``FOR UPDATE``) so two concurrent payouts cannot both spend the same balance.
    """
    business = await db.scalar(select(Business).where(Business.owner_telegram_id == telegram_id).with_for_update())
    if business is None:
        raise BusinessNotFound("Reseller with this Telegram id was not found")

    balance = await available_balance(db, business.id)
    if amount > balance:
        raise InsufficientBalance(f"Сумма выплаты {_money(amount)} больше доступного баланса {_money(balance)}")

    payout = PayoutRequest(
        id=uuid.uuid4(),
        business_id=business.id,
        amount=amount.quantize(_CENT),
        status=PayoutStatus.APPROVED,
        approved_at=datetime.now(timezone.utc),
    )
    db.add(payout)
    await db.flush()
    return payout, balance - amount


def _subscription_status(business: Business, has_paid: bool, now: datetime) -> SubscriptionStatus:
    """Same rule as ``client_service.effective_tariff``: a paid, unexpired tariff is active."""
    if not has_paid:
        return SubscriptionStatus.NONE
    if business.tariff is not Tariff.FREE and business.tariff_expires_at is not None:
        if business.tariff_expires_at > now:
            return SubscriptionStatus.ACTIVE
    return SubscriptionStatus.EXPIRED


async def list_businesses(db: AsyncSession, status: SubscriptionStatus | None = None) -> list[AdminBusiness]:
    """Every business with its subscription status and payment totals.

    Payment totals come from one grouped query over PAID invoices (no per-business queries). The subscription
    length is the sum of ``period_days`` of those invoices, in whole months. Active first, then newest first.
    """
    paid = (
        select(
            Invoice.business_id.label("business_id"),
            func.sum(Invoice.amount).label("total"),
            func.max(Invoice.paid_at).label("last_paid"),
            func.sum(Invoice.period_days).label("days"),
        )
        .where(Invoice.status == InvoiceStatus.PAID)
        .group_by(Invoice.business_id)
        .subquery()
    )
    result = await db.execute(
        select(Business, paid.c.total, paid.c.last_paid, paid.c.days).outerjoin(paid, paid.c.business_id == Business.id)
    )

    now = utcnow()
    items: list[tuple[SubscriptionStatus, AdminBusiness]] = []
    for business, total, last_paid, days in result.all():
        sub_status = _subscription_status(business, has_paid=total is not None, now=now)
        if status is not None and sub_status is not status:
            continue
        items.append(
            (
                sub_status,
                AdminBusiness(
                    id=business.id,
                    telegram_id=business.owner_telegram_id,
                    name=business.name,
                    created_at=business.created_at,
                    subscription_status=sub_status,
                    subscription_months=int(days or 0) // 30,
                    last_payment_date=last_paid,
                    total_paid=_money(Decimal(total) if total is not None else Decimal("0")),
                    is_reseller=business.referral_code is not None,
                ),
            )
        )

    order = {SubscriptionStatus.ACTIVE: 0, SubscriptionStatus.EXPIRED: 1, SubscriptionStatus.NONE: 2}
    items.sort(key=lambda pair: pair[1].created_at, reverse=True)  # stable: newest first within each group
    items.sort(key=lambda pair: order[pair[0]])
    return [item for _, item in items]
