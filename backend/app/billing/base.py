"""Payment provider abstraction."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.models.invoice import Invoice, InvoiceStatus, Provider


@dataclass(frozen=True, slots=True)
class PaymentResult:
    """What a provider returns after creating an invoice.

    Attributes:
        payment_url: redirect/pay link (Stars, Cryptomus) — ``None`` for bank transfers.
        qr_data: payload encoded in the QR (bank transfers).
        qr_image_path: PNG path relative to the static dir, e.g. ``qr/<invoice_id>.png``.
        provider_invoice_id: provider-side id / payment reference (idempotency key).
    """

    payment_url: str | None = None
    qr_data: str | None = None
    qr_image_path: str | None = None
    provider_invoice_id: str | None = None


class PaymentProvider(ABC):
    """Interface every payment provider must implement."""

    #: Provider identifier stored in ``invoices.provider``.
    name: Provider

    @abstractmethod
    async def create_invoice(self, invoice: Invoice) -> PaymentResult:
        """Create the payment on the provider side for an (already flushed) invoice."""

    @abstractmethod
    def verify_webhook(self, payload: Mapping[str, Any], signature: str | None) -> bool:
        """Return True only if the webhook payload is authentic (signature check)."""

    @abstractmethod
    def extract_status(self, payload: Mapping[str, Any]) -> InvoiceStatus:
        """Map a provider webhook payload to our :class:`InvoiceStatus`."""
