"""Billing tasks."""

from __future__ import annotations

import asyncio
import logging
from typing import Any
from uuid import UUID

from app.core.config import settings
from app.core.database import task_session
from app.services import billing_service
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _activate(invoice_id: UUID) -> bool:
    async with task_session() as session:
        return await billing_service.activate_subscription(session, invoice_id)


@celery_app.task(
    name="billing.activate_subscription",
    bind=True,
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    max_retries=5,
)
def activate_subscription(self: Any, invoice_id: str | UUID) -> dict[str, Any]:
    """Set the business tariff and ``tariff_expires_at`` from a PAID invoice (idempotent)."""
    activated = asyncio.run(_activate(UUID(str(invoice_id))))
    logger.info("activate_subscription: invoice=%s activated_now=%s", invoice_id, activated)
    return {"invoice_id": str(invoice_id), "activated": activated}


@celery_app.task(name="billing.notify_admin_verification")
def notify_admin_verification(invoice_id: str | UUID) -> dict[str, Any]:
    """STUB: tell the admin an invoice awaits verification (prints for now; bot integration later)."""
    print(  # noqa: T201 - intentional stub output
        f"[notify_admin_verification] invoice {invoice_id} awaits verification "
        f"(admin telegram id: {settings.TELEGRAM_ADMIN_ID})"
    )
    return {"invoice_id": str(invoice_id), "notified": True}
