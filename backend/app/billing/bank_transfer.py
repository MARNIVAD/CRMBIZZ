"""Bank-transfer providers with real QR generation: Sber/SBP-style (RU) and VietQR (VN).

* **Sber (RUB)** — payload follows the Russian payment-QR standard GOST R 56042 (``ST00012``,
  UTF-8): Russian banking apps (Sberbank Online, SBP-enabled apps) pre-fill the transfer by
  bank details. Note: ``https://qr.nspk.ru/...`` links are *issued by NSPK for registered
  merchants* (SBP merchant API), so they can't be generated locally; swap
  :class:`SberQRGenerator` for an NSPK API client once the merchant is registered.
* **VietQR (VND)** — standard NAPAS/EMVCo payload (with CRC16) when ``VIETNAM_BANK_CODE`` is a
  numeric 6-digit BIN (e.g. ``970436``); otherwise a QR of the ``img.vietqr.io`` link is produced.
  The ``img.vietqr.io`` link is always returned as the payment URL.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from urllib.parse import quote, urlencode

from app.billing.base import PaymentProvider, PaymentResult
from app.billing.qr_generator import save_qr_png
from app.core.config import Settings, settings
from app.core.exceptions import InvalidPaymentRequest, ProviderNotConfigured
from app.models.invoice import Invoice, InvoiceStatus, Provider


def payment_reference(invoice: Invoice) -> str:
    """Short unique reference put into the transfer purpose (also the provider invoice id)."""
    return f"BIZZ{invoice.id.hex[:12].upper()}"


def _require(values: Mapping[str, str], provider: str) -> None:
    """Raise :class:`ProviderNotConfigured` if any of the env values is empty."""
    missing = [key for key, value in values.items() if not value.strip()]
    if missing:
        raise ProviderNotConfigured(f"{provider} is not configured; set: {', '.join(missing)}")


class SberQRGenerator:
    """Builds the ST00012 payment-by-details string (Sber / SBP apps)."""

    def __init__(self, cfg: Settings = settings) -> None:
        self._cfg = cfg

    @staticmethod
    def _clean(value: str) -> str:
        """``|`` is the field separator in ST00012 — it must not appear in values."""
        return value.replace("|", " ").strip()

    def build_payload(self, *, amount: Decimal, purpose: str) -> str:
        """Return the ST00012 payload for ``amount`` roubles."""
        cfg = self._cfg
        _require(
            {
                "SBER_ACCOUNT_NUMBER": cfg.SBER_ACCOUNT_NUMBER,
                "SBER_BANK_BIC": cfg.SBER_BANK_BIC,
                "SBER_BANK_NAME": cfg.SBER_BANK_NAME,
                "SBER_RECIPIENT_NAME": cfg.SBER_RECIPIENT_NAME,
            },
            "Sber transfer",
        )
        if not re.fullmatch(r"\d{20}", cfg.SBER_ACCOUNT_NUMBER.strip()):
            raise ProviderNotConfigured("SBER_ACCOUNT_NUMBER must be 20 digits")
        if not re.fullmatch(r"\d{9}", cfg.SBER_BANK_BIC.strip()):
            raise ProviderNotConfigured("SBER_BANK_BIC must be 9 digits")

        kopecks = int((amount * 100).to_integral_value(rounding=ROUND_HALF_UP))
        fields: list[tuple[str, str]] = [
            ("Name", self._clean(cfg.SBER_RECIPIENT_NAME)[:160]),
            ("PersonalAcc", cfg.SBER_ACCOUNT_NUMBER.strip()),
            ("BankName", self._clean(cfg.SBER_BANK_NAME)[:45]),
            ("BIC", cfg.SBER_BANK_BIC.strip()),
        ]
        if cfg.SBER_CORR_ACCOUNT.strip():
            fields.append(("CorrespAcc", cfg.SBER_CORR_ACCOUNT.strip()))
        fields.append(("Sum", str(kopecks)))
        fields.append(("Purpose", self._clean(purpose)[:210]))
        return "ST00012|" + "|".join(f"{key}={value}" for key, value in fields)

    def generate(self, invoice: Invoice) -> PaymentResult:
        """Build the payload, render the PNG into ``static/qr`` and return the result (blocking)."""
        if invoice.currency != "RUB":
            raise InvalidPaymentRequest("Sber transfer supports RUB only")
        reference = payment_reference(invoice)
        payload = self.build_payload(amount=invoice.amount, purpose=f"Оплата тарифа {reference}")
        return PaymentResult(
            qr_data=payload,
            qr_image_path=save_qr_png(payload, invoice.id),
            provider_invoice_id=reference,
        )


def _tlv(tag: str, value: str) -> str:
    """EMVCo TLV: 2-char tag + 2-digit length + value."""
    return f"{tag}{len(value):02d}{value}"


def crc16_ccitt(data: bytes) -> int:
    """CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) as required by EMVCo QR."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


class VietQRGenerator:
    """Builds VietQR (NAPAS 24/7 fast transfer) payload and ``img.vietqr.io`` link."""

    IMG_URL = "https://img.vietqr.io/image/{bank}-{account}-compact.png"

    def __init__(self, cfg: Settings = settings) -> None:
        self._cfg = cfg

    def _check(self) -> None:
        _require(
            {
                "VIETNAM_BANK_CODE": self._cfg.VIETNAM_BANK_CODE,
                "VIETNAM_ACCOUNT_NUMBER": self._cfg.VIETNAM_ACCOUNT_NUMBER,
            },
            "VietQR transfer",
        )

    @staticmethod
    def _vnd(amount: Decimal) -> int:
        return int(amount.to_integral_value(rounding=ROUND_HALF_UP))

    def build_url(self, *, amount: Decimal, description: str) -> str:
        """``https://img.vietqr.io/image/{bank}-{account}-compact.png?amount=..&addInfo=..``."""
        self._check()
        base = self.IMG_URL.format(
            bank=quote(self._cfg.VIETNAM_BANK_CODE.strip(), safe=""),
            account=quote(self._cfg.VIETNAM_ACCOUNT_NUMBER.strip(), safe=""),
        )
        params: dict[str, str | int] = {"amount": self._vnd(amount), "addInfo": description}
        if self._cfg.VIETNAM_ACCOUNT_HOLDER.strip():
            params["accountName"] = self._cfg.VIETNAM_ACCOUNT_HOLDER.strip()
        return f"{base}?{urlencode(params, quote_via=quote)}"

    def build_emv_payload(self, *, amount: Decimal, description: str) -> str:
        """EMVCo/NAPAS payload. Requires ``VIETNAM_BANK_CODE`` to be a numeric 6-digit BIN."""
        self._check()
        bin_code = self._cfg.VIETNAM_BANK_CODE.strip()
        if not re.fullmatch(r"\d{6}", bin_code):
            raise ProviderNotConfigured("VIETNAM_BANK_CODE must be a 6-digit BIN for EMV payload")
        beneficiary = _tlv("00", bin_code) + _tlv("01", self._cfg.VIETNAM_ACCOUNT_NUMBER.strip())
        merchant_info = _tlv("00", "A000000727") + _tlv("01", beneficiary) + _tlv("02", "QRIBFTTA")
        ascii_desc = re.sub(r"[^A-Za-z0-9 ]", "", description)[:50]
        body = (
            _tlv("00", "01")  # payload format indicator
            + _tlv("01", "12")  # dynamic QR (amount included)
            + _tlv("38", merchant_info)
            + _tlv("53", "704")  # VND
            + _tlv("54", str(self._vnd(amount)))
            + _tlv("58", "VN")
            + _tlv("62", _tlv("08", ascii_desc))
            + "6304"
        )
        return f"{body}{crc16_ccitt(body.encode('ascii')):04X}"

    def generate(self, invoice: Invoice) -> PaymentResult:
        """Build link + QR PNG (blocking)."""
        if invoice.currency != "VND":
            raise InvalidPaymentRequest("VietQR transfer supports VND only")
        reference = payment_reference(invoice)
        url = self.build_url(amount=invoice.amount, description=reference)
        if re.fullmatch(r"\d{6}", self._cfg.VIETNAM_BANK_CODE.strip()):
            qr_data = self.build_emv_payload(amount=invoice.amount, description=reference)
        else:
            qr_data = url
        return PaymentResult(
            payment_url=url,
            qr_data=qr_data,
            qr_image_path=save_qr_png(qr_data, invoice.id),
            provider_invoice_id=reference,
        )


class _BankTransferProvider(PaymentProvider):
    """Shared behaviour: manual flow (QR → user pays → screenshot → admin verifies), no webhooks."""

    def verify_webhook(self, payload: Mapping[str, Any], signature: str | None) -> bool:
        """Bank transfers have no webhooks: always reject."""
        return False

    def extract_status(self, payload: Mapping[str, Any]) -> InvoiceStatus:
        raise InvalidPaymentRequest("Bank transfers are confirmed manually, not by webhook")


class SberTransferProvider(_BankTransferProvider):
    """Provider ``bank_transfer_sber`` (RUB)."""

    name = Provider.BANK_TRANSFER_SBER

    def __init__(self, generator: SberQRGenerator | None = None) -> None:
        self._generator = generator or SberQRGenerator()

    async def create_invoice(self, invoice: Invoice) -> PaymentResult:
        """Generate the QR in a worker thread (Pillow/disk are blocking)."""
        return await asyncio.to_thread(self._generator.generate, invoice)


class VietnamTransferProvider(_BankTransferProvider):
    """Provider ``bank_transfer_vietnam`` (VND)."""

    name = Provider.BANK_TRANSFER_VIETNAM

    def __init__(self, generator: VietQRGenerator | None = None) -> None:
        self._generator = generator or VietQRGenerator()

    async def create_invoice(self, invoice: Invoice) -> PaymentResult:
        """Generate the QR in a worker thread (Pillow/disk are blocking)."""
        return await asyncio.to_thread(self._generator.generate, invoice)

