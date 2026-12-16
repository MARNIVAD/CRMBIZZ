"""Unit tests for QR generation (no database needed)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from PIL import Image

from app.billing import bank_transfer
from app.billing.bank_transfer import SberQRGenerator, VietQRGenerator, crc16_ccitt
from app.core.config import Settings
from app.core.exceptions import ProviderNotConfigured
from app.models.invoice import Invoice


def _cfg(tmp_path: Path, **kw: str) -> Settings:
    base = dict(
        STATIC_DIR=tmp_path,
        SBER_ACCOUNT_NUMBER="40702810938000000001",
        SBER_BANK_BIC="044525225",
        SBER_BANK_NAME="PAO SBERBANK",
        SBER_RECIPIENT_NAME="OOO Bizz",
        VIETNAM_BANK_CODE="970436",
        VIETNAM_ACCOUNT_NUMBER="0123456789",
        VIETNAM_ACCOUNT_HOLDER="BIZZ",
    )
    base.update(kw)
    return Settings(_env_file=None, **base)


def _invoice(currency: str, amount: str) -> Invoice:
    return Invoice(id=uuid.uuid4(), amount=Decimal(amount), currency=currency)


def test_crc16_known_vector() -> None:
    assert crc16_ccitt(b"123456789") == 0x29B1


def test_sber_png_and_payload(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = _cfg(tmp_path)
    monkeypatch.setattr("app.billing.qr_generator.settings", cfg)
    inv = _invoice("RUB", "990.00")
    result = SberQRGenerator(cfg).generate(inv)
    assert result.qr_data and result.qr_data.startswith("ST00012|")
    assert "Sum=99000" in result.qr_data
    png = tmp_path / result.qr_image_path
    assert png.exists()
    assert Image.open(png).format == "PNG"


def test_sber_not_configured(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path, SBER_ACCOUNT_NUMBER="")
    with pytest.raises(ProviderNotConfigured):
        SberQRGenerator(cfg).build_payload(amount=Decimal("1"), purpose="x")


def test_vietqr_url_and_emv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = _cfg(tmp_path)
    monkeypatch.setattr("app.billing.qr_generator.settings", cfg)
    inv = _invoice("VND", "250000.00")
    result = VietQRGenerator(cfg).generate(inv)
    assert result.payment_url and result.payment_url.startswith(
        "https://img.vietqr.io/image/970436-0123456789-compact.png?amount=250000&addInfo=BIZZ"
    )
    payload = result.qr_data or ""
    assert payload.startswith("000201") and "5802VN" in payload
    assert crc16_ccitt(payload[:-4].encode()) == int(payload[-4:], 16)
    assert (tmp_path / result.qr_image_path).exists()


def test_vietqr_fallback_to_url_for_alpha_bank_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = _cfg(tmp_path, VIETNAM_BANK_CODE="VCB")
    monkeypatch.setattr("app.billing.qr_generator.settings", cfg)
    result = VietQRGenerator(cfg).generate(_invoice("VND", "100000"))
    assert result.qr_data == result.payment_url
    assert "VCB-0123456789" in (result.payment_url or "")


def test_module_exports() -> None:
    assert hasattr(bank_transfer, "SberTransferProvider")
