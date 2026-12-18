"""Business referral link, QR code and click statistics (the "Привлечение клиентов" screen).

The link is ``https://t.me/<bot username>?start=b_<business_id>``: the bot (``bot/handlers/start.py``) reads the
parameter and links the customer to the business. Clients count as "attracted" when they came through this
link or the QR code, i.e. ``clients.source = qr_registration``; manually added clients are not counted, so the
conversion is not diluted by them.
"""

from __future__ import annotations

import io
import uuid
from dataclasses import dataclass

import qrcode
import qrcode.image.svg
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.business import Business
from app.models.click_tracking import ClickSource, ClickTracking
from app.models.client import Client, ClientSource

START_PREFIX = "b_"


def referral_link(business_id: uuid.UUID) -> str:
    """The Telegram deep link of a business."""
    return f"https://t.me/{settings.TELEGRAM_BOT_USERNAME}?start={START_PREFIX}{business_id}"


def qr_svg(data: str) -> str:
    """The link as an SVG QR code (text, ready to embed)."""
    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=4)
    qr.add_data(data)
    qr.make(fit=True)
    buffer = io.BytesIO()
    qr.make_image(image_factory=qrcode.image.svg.SvgPathImage).save(buffer)
    return buffer.getvalue().decode("utf-8")


@dataclass(frozen=True, slots=True)
class LinkStats:
    total_clicks: int
    total_clients: int
    conversion_rate: float  # total_clients / total_clicks * 100, two decimals; 0.0 when there are no clicks


async def link_stats(db: AsyncSession, business_id: uuid.UUID) -> LinkStats:
    """Clicks on the link/QR and the clients they brought in."""
    total_clicks = int(
        await db.scalar(select(func.count()).select_from(ClickTracking).where(ClickTracking.business_id == business_id))
        or 0
    )
    total_clients = int(
        await db.scalar(
            select(func.count())
            .select_from(Client)
            .where(Client.business_id == business_id, Client.source == ClientSource.QR_REGISTRATION.value)
        )
        or 0
    )
    rate = round(total_clients / total_clicks * 100, 2) if total_clicks else 0.0
    return LinkStats(total_clicks=total_clicks, total_clients=total_clients, conversion_rate=rate)


async def record_click(db: AsyncSession, business_id: uuid.UUID, source: ClickSource) -> bool:
    """Store one click. Returns False when the business does not exist or is inactive (nothing is stored)."""
    business = await db.scalar(select(Business.id).where(Business.id == business_id, Business.is_active.is_(True)))
    if business is None:
        return False
    db.add(ClickTracking(business_id=business_id, source=source))
    await db.flush()
    return True


__all__ = ["LinkStats", "link_stats", "qr_svg", "record_click", "referral_link"]
