"""Admin endpoints (whole router requires the ``admin`` role)."""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends

from app.api.v1.dependencies import AdminUser, DbSession, require_admin
from app.core.exceptions import AdminForbidden
from app.models.invoice import InvoiceStatus
from app.schemas.invoice import InvoiceResponse
from app.schemas.payment import AdminVerify
from app.services import billing_service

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
