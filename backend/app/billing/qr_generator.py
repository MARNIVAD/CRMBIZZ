"""QR code helpers built on ``qrcode`` + Pillow."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

import qrcode
from PIL import Image
from qrcode.constants import ERROR_CORRECT_M

from app.core.config import settings

QR_SUBDIR = "qr"
STATIC_URL_PREFIX = "/static"


def qr_directory() -> Path:
    """Directory where QR PNGs are stored (``<STATIC_DIR>/qr``); created on demand."""
    directory = settings.STATIC_DIR / QR_SUBDIR
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def render_qr(data: str, *, box_size: int = 10, border: int = 4) -> Image.Image:
    """Render ``data`` as a black-on-white QR code and return a Pillow image."""
    qr = qrcode.QRCode(version=None, error_correction=ERROR_CORRECT_M, box_size=box_size, border=border)
    qr.add_data(data)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").get_image().convert("RGB")


def save_qr_png(data: str, invoice_id: uuid.UUID) -> str:
    """Render ``data`` into ``<STATIC_DIR>/qr/<invoice_id>.png`` atomically.

    Blocking (CPU + disk): call via ``asyncio.to_thread`` from async code.

    Returns:
        Path relative to the static dir (``qr/<invoice_id>.png``), stored in ``Invoice.qr_image_path``.
    """
    directory = qr_directory()
    final_path = directory / f"{invoice_id}.png"
    tmp_path = directory / f".{invoice_id}.{os.getpid()}.tmp"
    try:
        render_qr(data).save(tmp_path, format="PNG")
        os.replace(tmp_path, final_path)
    finally:
        tmp_path.unlink(missing_ok=True)
    return f"{QR_SUBDIR}/{invoice_id}.png"


def public_qr_url(relative_path: str | None) -> str | None:
    """Public URL under which the static mount serves a stored QR image."""
    if not relative_path:
        return None
    return f"{STATIC_URL_PREFIX}/{relative_path}"
