"""Payment-related request schemas."""

from __future__ import annotations

import enum
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.business import Tariff
from app.models.invoice import Provider
from app.schemas.invoice import InvoiceResponse
from app.services.sanitize import SafeStr


class PaymentCreate(BaseModel):
    """Create an invoice for a tariff purchase."""

    model_config = ConfigDict(use_enum_values=False)

    tariff: Tariff
    provider: Provider
    period_days: int = Field(default=30, ge=1, le=366)

    @model_validator(mode="after")
    def _no_free_purchase(self) -> PaymentCreate:
        if self.tariff is Tariff.FREE:
            raise ValueError("The free tariff cannot be purchased")
        return self


class PaymentCreated(BaseModel):
    """Result of invoice creation: either ``payment_url`` or QR data/image."""

    invoice: InvoiceResponse
    payment_url: str | None = None
    qr_code_data: str | None = None
    qr_image_url: str | None = Field(default=None, description="Public URL of the QR PNG")


class ScreenshotUpload(BaseModel):
    """Attach a payment screenshot (Telegram ``file_id``) to an invoice."""

    model_config = ConfigDict(str_strip_whitespace=True)

    invoice_id: uuid.UUID
    screenshot_file_id: str = Field(min_length=1, max_length=200)


class AdminAction(str, enum.Enum):
    """Admin decision on an invoice."""

    APPROVE = "approve"
    REJECT = "reject"


class AdminVerify(BaseModel):
    """Admin approval/rejection of an invoice."""

    model_config = ConfigDict(str_strip_whitespace=True)

    admin_telegram_id: int = Field(gt=0)
    action: AdminAction
    reason: SafeStr | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _reason_on_reject(self) -> AdminVerify:
        if self.action is AdminAction.REJECT and not self.reason:
            raise ValueError("reason is required when rejecting an invoice")
        return self
