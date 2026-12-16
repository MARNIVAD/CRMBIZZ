"""Invoice schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.models.invoice import InvoiceStatus


class InvoiceResponse(BaseModel):
    """Invoice as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    provider: str
    provider_invoice_id: str | None
    tariff: str
    period_days: int
    amount: Decimal
    currency: str
    status: InvoiceStatus
    payment_url: str | None
    qr_code_data: str | None
    qr_image_path: str | None
    screenshot_file_id: str | None
    verified_by_admin: int | None
    verified_at: datetime | None
    rejection_reason: str | None
    created_at: datetime
    paid_at: datetime | None
    activated_at: datetime | None
