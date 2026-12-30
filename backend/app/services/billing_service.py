"""Billing: pricing, invoice creation via providers, screenshot upload, admin verification, activation."""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing import get_provider
from app.core.exceptions import (
    BusinessNotFound,
    InvalidInvoiceState,
    InvalidPaymentRequest,
    InvoiceNotFound,
)
from app.models.base import utcnow
from app.core.tariff_grid import step_for_limit
from app.models.business import Business, Tariff
from app.models.invoice import Invoice, InvoiceStatus, Provider
from app.schemas.payment import AdminAction, AdminVerify, PaymentCreate
from app.services import referral_commission, referral_service

logger = logging.getLogger(__name__)

PROVIDER_CURRENCY: dict[Provider, str] = {
    Provider.TELEGRAM_STARS: "XTR",
    Provider.CRYPTOMUS: "USDT",
    Provider.BANK_TRANSFER_SBER: "RUB",
    Provider.BANK_TRANSFER_VIETNAM: "VND",
}

# Price per 30 days. RUB is taken from the tariff grid (the single source of truth, app/core/tariff_grid.py):
#   Tariff.START    -> the 200 step, 990 RUB
#   Tariff.BUSINESS -> the 2500 step, 2990 RUB
# VND and USDT are not in the grid (the grid is in RUB only). They stay as they were and are NOT re-priced here.
# XTR (Telegram Stars) is removed: the provider is a placeholder and Telegram Stars is not part of the product.
PRICES: dict[Tariff, dict[str, Decimal]] = {
    Tariff.START: {
        "RUB": step_for_limit(200).monthly_price,
        "VND": Decimal("250000"),
        "USDT": Decimal("10"),
    },
    Tariff.BUSINESS: {
        "RUB": step_for_limit(2500).monthly_price,
        "VND": Decimal("750000"),
        "USDT": Decimal("30"),
    },
}

_BASE_PERIOD_DAYS = 30
_TARIFF_RANK: dict[Tariff, int] = {Tariff.FREE: 0, Tariff.START: 1, Tariff.BUSINESS: 2}
_VERIFIABLE = (InvoiceStatus.AWAITING_VERIFICATION, InvoiceStatus.MANUAL_REVIEW)
_SCREENSHOT_ALLOWED = (InvoiceStatus.PENDING, InvoiceStatus.AWAITING_VERIFICATION)


def calculate_price(tariff: Tariff, currency: str, period_days: int) -> Decimal:
    """Price for ``period_days`` (pro-rated from the 30-day price), rounded to 2 places."""
    try:
        base = PRICES[tariff][currency]
    except KeyError as exc:
        raise InvalidPaymentRequest(f"No price for tariff '{tariff.value}' in {currency}") from exc
    return (base * period_days / _BASE_PERIOD_DAYS).quantize(Decimal("0.01"))


async def create_invoice(db: AsyncSession, business: Business, data: PaymentCreate) -> Invoice:
    """Create an invoice and let the provider fill in payment_url / QR data.

    The invoice is flushed first (the id is used for the QR file name). If the provider
    raises, the exception propagates and ``get_db`` rolls the whole transaction back.
    """
    currency = PROVIDER_CURRENCY[data.provider]
    invoice = Invoice(
        id=uuid.uuid4(),
        business_id=business.id,
        provider=data.provider.value,
        tariff=data.tariff.value,
        period_days=data.period_days,
        amount=calculate_price(data.tariff, currency, data.period_days),
        currency=currency,
        status=InvoiceStatus.PENDING,
    )
    db.add(invoice)
    await db.flush()

    result = await get_provider(data.provider).create_invoice(invoice)
    invoice.payment_url = result.payment_url
    invoice.qr_code_data = result.qr_data
    invoice.qr_image_path = result.qr_image_path
    invoice.provider_invoice_id = result.provider_invoice_id
    await db.flush()
    return invoice


async def get_invoice(
    db: AsyncSession, invoice_id: uuid.UUID, *, business_id: uuid.UUID | None = None, lock: bool = False
) -> Invoice:
    """Load an invoice (optionally tenant-scoped and row-locked)."""
    stmt = select(Invoice).where(Invoice.id == invoice_id)
    if business_id is not None:
        stmt = stmt.where(Invoice.business_id == business_id)
    if lock:
        stmt = stmt.with_for_update()
    invoice = await db.scalar(stmt)
    if invoice is None:
        raise InvoiceNotFound()
    return invoice


async def attach_screenshot(db: AsyncSession, business_id: uuid.UUID, invoice_id: uuid.UUID, file_id: str) -> Invoice:
    """Store the Telegram ``file_id`` and move the invoice to ``awaiting_verification``."""
    invoice = await get_invoice(db, invoice_id, business_id=business_id, lock=True)
    if invoice.status not in _SCREENSHOT_ALLOWED:
        raise InvalidInvoiceState(f"Cannot upload a screenshot for an invoice in status '{invoice.status.value}'")
    invoice.screenshot_file_id = file_id
    invoice.status = InvoiceStatus.AWAITING_VERIFICATION
    await db.flush()
    return invoice


async def verify_invoice(db: AsyncSession, invoice_id: uuid.UUID, data: AdminVerify) -> Invoice:
    """Admin approves (→ ``paid``) or rejects (→ ``rejected``) an invoice.

    Approval only marks the invoice as paid; subscription activation is done by the
    ``activate_subscription`` Celery task (dispatched by the endpoint after commit).
    """
    # Authorisation (admin role) is enforced by the endpoint dependency ``require_admin``.
    invoice = await get_invoice(db, invoice_id, lock=True)
    if invoice.status not in _VERIFIABLE:
        raise InvalidInvoiceState(f"Invoice in status '{invoice.status.value}' cannot be verified")

    now = utcnow()
    invoice.verified_by_admin = data.admin_telegram_id
    invoice.verified_at = now
    if data.action is AdminAction.APPROVE:
        invoice.status = InvoiceStatus.PAID
        invoice.paid_at = now
        invoice.rejection_reason = None
        # Right after the status becomes paid: the referrer's commission on this invoice.
        await referral_commission.calculate_and_save_commission(db, invoice.id)
    else:
        invoice.status = InvoiceStatus.REJECTED
        invoice.rejection_reason = data.reason
    await db.flush()
    return invoice


async def activate_subscription(db: AsyncSession, invoice_id: uuid.UUID) -> bool:
    """Apply a PAID invoice to the business: set tariff + expiry, accrue referral reward.

    Idempotent (``invoice.activated_at`` guard + row lock). Returns True if activation happened now.
    """
    invoice = await get_invoice(db, invoice_id, lock=True)
    if invoice.status is not InvoiceStatus.PAID:
        raise InvalidInvoiceState("Only paid invoices can be activated")
    if invoice.activated_at is not None:
        return False

    business = await db.scalar(select(Business).where(Business.id == invoice.business_id).with_for_update())
    if business is None:
        raise BusinessNotFound()

    now = utcnow()
    purchased = Tariff(invoice.tariff)
    current_active = (
        business.tariff is not Tariff.FREE
        and business.tariff_expires_at is not None
        and business.tariff_expires_at > now
    )
    if current_active and _TARIFF_RANK[business.tariff] > _TARIFF_RANK[purchased]:
        # Never downgrade a higher active plan; just extend it.
        logger.warning("Invoice %s: business %s already has a higher active tariff", invoice.id, business.id)
        base = business.tariff_expires_at
    else:
        # Renewal of the same plan stacks time; an upgrade/new plan starts now.
        base = business.tariff_expires_at if current_active and business.tariff is purchased else now
        business.tariff = purchased
    assert base is not None
    business.tariff_expires_at = base + timedelta(days=invoice.period_days)

    invoice.activated_at = now
    await db.flush()
    await referral_service.accrue_referral_reward(db, invoice, paid_at=now)
    return True

