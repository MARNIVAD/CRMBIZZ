"""Admin endpoints (whole router requires the ``admin`` role)."""

from __future__ import annotations

import logging
import uuid
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.v1.dependencies import AdminUser, DbSession, require_admin
from app.core.exceptions import AdminForbidden
from app.models.invoice import InvoiceStatus
from app.schemas.admin_panel import AdminBusiness, AdminOverview, PayoutCreate, PayoutResult, ResellerRow, SubscriptionStatus
from app.schemas.invoice import InvoiceResponse
from app.schemas.payment import AdminVerify
from app.services import admin_panel_service, billing_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.post("/verify_invoice/{invoice_id}", response_model=InvoiceResponse)
async def verify_invoice(invoice_id: uuid.UUID, payload: AdminVerify, admin: AdminUser, db: DbSession) -> InvoiceResponse:
    """Approve (→ paid + subscription activation task) or reject (→ rejected, with reason) an invoice.

    ``admin_telegram_id`` in the body must match the authenticated admin (audit trail integrity).
    """
    if payload.admin_telegram_id != admin.telegram_id:
        raise AdminForbidden("admin_telegram_id does not match the authenticated admin")
    invoice = await billing_service.verify_invoice(db, invoice_id, payload)
    response = InvoiceResponse.model_validate(invoice)
    await db.commit()  # the worker must see ``paid`` before activation starts

    if invoice.status is InvoiceStatus.PAID:
        try:
            from app.tasks.billing_tasks import activate_subscription

            activate_subscription.delay(str(invoice.id))
        except Exception:  # noqa: BLE001
            # Invoice stays PAID with activated_at NULL: the task is idempotent and can be re-run.
            logger.exception("Could not enqueue activate_subscription for invoice %s", invoice.id)
    return response


@router.get("/overview", response_model=AdminOverview)
async def overview(db: DbSession) -> AdminOverview:
    """Platform totals: businesses, resellers, paid revenue and reseller balances not yet paid out."""
    return await admin_panel_service.overview(db)


@router.get("/resellers", response_model=list[ResellerRow])
async def list_resellers(db: DbSession) -> list[ResellerRow]:
    """Every business that has claimed a referral code, with its referral figures and balance."""
    return await admin_panel_service.list_resellers(db)


@router.post("/resellers/{telegram_id}/payout", response_model=PayoutResult)
async def payout_reseller(telegram_id: int, payload: PayoutCreate, db: DbSession) -> PayoutResult:
    """Approve a payout from the reseller's balance. Rejected with 422 if it exceeds the balance."""
    _, new_balance = await admin_panel_service.create_payout(db, telegram_id, Decimal(str(payload.amount)))
    await db.commit()
    return PayoutResult(success=True, new_balance=float(new_balance.quantize(Decimal("0.01"))))


@router.get("/businesses", response_model=list[AdminBusiness])
async def list_businesses(
    db: DbSession,
    status: Annotated[SubscriptionStatus | None, Query(description="active | expired | none; omit for all")] = None,
) -> list[AdminBusiness]:
    """All businesses with subscription status, months, last payment and total paid. Active first, newest first."""
    return await admin_panel_service.list_businesses(db, status)
