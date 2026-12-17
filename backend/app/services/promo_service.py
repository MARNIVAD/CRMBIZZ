"""Promo-code redemption: the client shows the code from a campaign message, the owner redeems it."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import PromoCodeAlreadyRedeemed, PromoCodeNotFound
from app.models.base import utcnow
from app.models.campaign import Campaign
from app.models.client import Client
from app.models.message_log import MessageLog
from app.schemas.promos import RedeemResponse
from app.services.return_service import client_display_name


async def redeem(db: AsyncSession, business_id: uuid.UUID, promo_code: str) -> RedeemResponse:
    """Mark the message carrying ``promo_code`` as redeemed.

    The lookup is scoped to ``business_id``: codes are only unique inside a business, and another
    business's code looks exactly like an unknown one (404, no information leaks). The row is locked
    (``FOR UPDATE``), so of several parallel requests for the same code exactly one succeeds and the
    others get 409.

    Raises:
        PromoCodeNotFound: no such code in this business.
        PromoCodeAlreadyRedeemed: it was redeemed before.
    """
    log = await db.scalar(
        select(MessageLog)
        .where(MessageLog.business_id == business_id, MessageLog.promo_code == promo_code)
        .with_for_update()
    )
    if log is None:
        raise PromoCodeNotFound()
    if log.is_redeemed:
        raise PromoCodeAlreadyRedeemed()

    now = utcnow()
    log.is_redeemed = True
    log.redeemed_at = now
    await db.flush()

    # client_id is SET NULL when the client is deleted, source_id is a plain column: both may be gone.
    client = await db.get(Client, log.client_id) if log.client_id is not None else None
    campaign = await db.scalar(select(Campaign).where(Campaign.id == log.source_id)) if log.source_id else None
    return RedeemResponse(
        client_name=client_display_name(client) if client is not None else "—",
        campaign_name=campaign.name if campaign is not None else "—",
        redeemed_at=now,
    )
