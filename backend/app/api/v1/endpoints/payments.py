"""Payment endpoints: create invoice, upload screenshot, provider webhooks (stub)."""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request, status

from app.api.v1.dependencies import CurrentBusiness, DbSession
from app.billing.qr_generator import public_qr_url
from app.models.invoice import Provider
from app.schemas.invoice import InvoiceResponse
from app.schemas.payment import PaymentCreate, PaymentCreated, ScreenshotUpload
from app.services import billing_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/payments", tags=["payments"])
webhooks_router = APIRouter(prefix="/webhooks", tags=["webhooks"])


def _notify_admin(invoice_id: str) -> None:
    """Enqueue the admin notification; a broker outage must not fail the request."""
    try:
        from app.tasks.billing_tasks import notify_admin_verification

        notify_admin_verification.delay(invoice_id)
    except Exception:  # noqa: BLE001
        logger.exception("Could not enqueue notify_admin_verification for invoice %s", invoice_id)


@router.post("/create", response_model=PaymentCreated, status_code=status.HTTP_201_CREATED)
async def create_payment(payload: PaymentCreate, business: CurrentBusiness, db: DbSession) -> PaymentCreated:
    """Create an invoice. Returns ``payment_url`` or ``qr_code_data`` + ``qr_image_path``/``qr_image_url``."""
    invoice = await billing_service.create_invoice(db, business, payload)
    return PaymentCreated(
        invoice=InvoiceResponse.model_validate(invoice),
        payment_url=invoice.payment_url,
        qr_code_data=invoice.qr_code_data,
        qr_image_url=public_qr_url(invoice.qr_image_path),
    )


@router.post("/upload_screenshot", response_model=InvoiceResponse)
async def upload_screenshot(payload: ScreenshotUpload, business: CurrentBusiness, db: DbSession) -> InvoiceResponse:
    """Attach a Telegram ``file_id`` to the invoice, mark it awaiting verification, notify the admin."""
    invoice = await billing_service.attach_screenshot(db, business.id, payload.invoice_id, payload.screenshot_file_id)
    response = InvoiceResponse.model_validate(invoice)
    await db.commit()  # make the change visible to the worker before enqueueing
    _notify_admin(str(invoice.id))
    return response


@webhooks_router.post("/{provider}", status_code=status.HTTP_200_OK)
async def provider_webhook(
    provider: Provider,
    request: Request,
    x_signature: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """STUB: logs the payload. Signature verification / status mapping come with real providers."""
    raw = await request.body()
    logger.info(
        "Webhook from %s (signature present: %s): %s", provider.value, x_signature is not None, raw[:4096]
    )
    return {"received": True, "provider": provider.value}
