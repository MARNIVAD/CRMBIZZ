"""Cryptomus provider — STUB (not implemented yet)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.billing.base import PaymentProvider, PaymentResult
from app.core.exceptions import ProviderNotImplemented
from app.models.invoice import Invoice, InvoiceStatus, Provider


class CryptomusProvider(PaymentProvider):
    """Placeholder for Cryptomus (USDT)."""

    name = Provider.CRYPTOMUS

    async def create_invoice(self, invoice: Invoice) -> PaymentResult:
        raise ProviderNotImplemented("Cryptomus is not implemented yet")

    def verify_webhook(self, payload: Mapping[str, Any], signature: str | None) -> bool:
        return False

    def extract_status(self, payload: Mapping[str, Any]) -> InvoiceStatus:
        raise ProviderNotImplemented("Cryptomus is not implemented yet")
