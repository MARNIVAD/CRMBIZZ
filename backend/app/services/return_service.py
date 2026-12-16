"""Return tracking: manual confirmation (CSV matching and ROI stats are added in later steps)."""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import InvalidPromoCode
from app.models.base import utcnow
from app.models.business import Business, Tariff
from app.models.client import Client
from app.models.invoice import Invoice, InvoiceStatus
from app.models.return_event import ReturnEvent, ReturnSource
from app.schemas.returns import (
    ReturnConfirmRequest,
    ReturnsBySource,
    ReturnStatsResponse,
    StatsPeriod,
)
from app.services import billing_service, client_service

DEFAULT_CURRENCY = "RUB"
_CENT = Decimal("0.01")


def client_display_name(client: Client) -> str:
    """"First Last" (just the first name when there is no last name)."""
    return " ".join(part for part in (client.first_name, client.last_name) if part)


async def confirm_return(
    db: AsyncSession,
    business: Business,
    confirmed_by_telegram_id: int,
    data: ReturnConfirmRequest,
) -> tuple[ReturnEvent, Client]:
    """Record a manually confirmed return (``source='manual'``, ``returned_at=now``).

    Raises:
        ClientNotFound: the client doesn't exist or belongs to another business (same 404).
        InvalidPromoCode: ``promo_code`` is unknown for this business or is another client's code.
    """
    client = await client_service.get_client(db, business.id, data.client_id)

    if data.promo_code is not None:
        # Codes are globally unique; scoping the lookup to the business means a code of someone
        # else's business looks exactly like an unknown one.
        code_owner = await db.scalar(
            select(Client).where(Client.promo_code == data.promo_code, Client.business_id == business.id)
        )
        if code_owner is None:
            raise InvalidPromoCode("Promo code not found")
        if code_owner.id != client.id:
            raise InvalidPromoCode("Promo code belongs to another client")

    event = ReturnEvent(
        business_id=business.id,
        client_id=client.id,
        check_amount=Decimal(str(data.check_amount)),
        promo_code_used=data.promo_code,
        confirmed_by_admin=confirmed_by_telegram_id,
        source=ReturnSource.MANUAL,
        returned_at=utcnow(),
    )
    db.add(event)
    await db.flush()
    return event, client


def _money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


async def _billing_currency(db: AsyncSession, business_id: uuid.UUID) -> str:
    """Currency the business pays in: that of its latest paid invoice (``RUB`` if it never paid).

    Return amounts carry no currency of their own, so revenue is assumed to be in the same
    currency as the subscription: that is what makes ``revenue / cost`` a meaningful ratio.
    """
    currency = await db.scalar(
        select(Invoice.currency)
        .where(Invoice.business_id == business_id, Invoice.status == InvoiceStatus.PAID)
        .order_by(Invoice.paid_at.desc().nulls_last(), Invoice.created_at.desc())
        .limit(1)
    )
    return currency or DEFAULT_CURRENCY


def subscription_cost(tariff: Tariff, currency: str, days: int) -> Decimal:
    """Price of ``tariff`` for ``days`` (30-day price pro-rated); zero for the free tariff.

    Raises:
        InvalidPaymentRequest: a paid tariff has no price in ``currency`` (misconfigured PRICES).
    """
    if tariff is Tariff.FREE:
        return Decimal("0")
    return billing_service.calculate_price(tariff, currency, days)


async def get_return_stats(db: AsyncSession, business: Business, period: StatsPeriod) -> ReturnStatsResponse:
    """ROI statistics of ``business`` for the last ``period`` (a rolling window ending now).

    Counts return events with ``returned_at`` in ``[now - period, now]`` (the visit date, not the
    time the row was inserted, so an old CSV uploaded today lands in the right period).
    """
    period_end = utcnow()
    period_start = period_end - timedelta(days=period.days)

    totals = await db.execute(
        select(func.count(ReturnEvent.id), func.coalesce(func.sum(ReturnEvent.check_amount), 0)).where(
            ReturnEvent.business_id == business.id,
            ReturnEvent.returned_at >= period_start,
            ReturnEvent.returned_at <= period_end,
        )
    )
    total_returns, revenue_raw = totals.one()
    revenue = _money(Decimal(revenue_raw))

    by_source_rows = await db.execute(
        select(ReturnEvent.source, func.count(ReturnEvent.id))
        .where(
            ReturnEvent.business_id == business.id,
            ReturnEvent.returned_at >= period_start,
            ReturnEvent.returned_at <= period_end,
        )
        .group_by(ReturnEvent.source)
    )
    by_source = ReturnsBySource(**{source.value: count for source, count in by_source_rows})

    tariff = client_service.effective_tariff(business, period_end)
    currency = await _billing_currency(db, business.id)
    cost = _money(subscription_cost(tariff, currency, period.days))
    avg_check = _money(revenue / total_returns) if total_returns else Decimal("0.00")
    roi = round(float(revenue / cost), 2) if cost > 0 else None

    return ReturnStatsResponse(
        period=period,
        period_start=period_start,
        period_end=period_end,
        total_returns=total_returns,
        total_revenue=float(revenue),
        avg_check=float(avg_check),
        tariff=tariff.value,
        currency=currency,
        subscription_cost=float(cost),
        roi=roi,
        returns_by_source=by_source,
    )
