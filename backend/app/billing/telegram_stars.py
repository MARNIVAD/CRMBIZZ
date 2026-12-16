"""Telegram Stars provider — STUB (not implemented yet)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.billing.base import PaymentProvider, PaymentResult
from app.core.exceptions import ProviderNotImplemented
from app.models.invoice import Invoice, InvoiceStatus, Provider


class TelegramStarsProvider(PaymentProvider):
    """Placeholder for Telegram Stars (currency ``XTR``)."""

    name = Provider.TELEGRAM_STARS

    async def create_invoice(self, invoice: Invoice) -> PaymentResult:
        raise ProviderNotImplemented("Telegram Stars is not implemented yet")

    def verify_webhook(self, payload: Mapping[str, Any], signature: str | None) -> bool:
        return False

    def extract_status(self, payload: Mapping[str, Any]) -> InvoiceStatus:
        raise ProviderNotImplemented("Telegram Stars is not implemented yet")
