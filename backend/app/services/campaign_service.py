"""Campaign sending: start (API side) and the delivery loop (Celery side)."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import CampaignNotFound, InvalidCampaignState
from app.models.base import utcnow
from app.models.campaign import Campaign, CampaignStatus
from app.models.message_log import MessageLog, MessageStatus, SourceType
from app.services import segment, telegram_client
from app.services.codes import random_code
from app.services.telegram_client import SendOutcome, SendResult

logger = logging.getLogger(__name__)

STARTABLE = (CampaignStatus.DRAFT, CampaignStatus.SCHEDULED)
PROMO_CODE_LENGTH = 4
PROMO_PLACEHOLDER = "{promo_code}"
_MAX_PROMO_ATTEMPTS = 20
Sender = Callable[[httpx.AsyncClient, int, str], Awaitable[SendResult]]

_OUTCOME_TO_STATUS = {
    SendOutcome.SENT: MessageStatus.SENT,
    SendOutcome.BLOCKED: MessageStatus.BLOCKED,
    SendOutcome.FAILED: MessageStatus.FAILED,
}


async def start_campaign(
    db: AsyncSession, business_id: uuid.UUID, campaign_id: uuid.UUID
) -> tuple[Campaign, CampaignStatus]:
    """Move a draft/scheduled campaign to ``sending``; returns ``(campaign, previous_status)``.

    The caller then enqueues the Celery task and, if that fails, restores ``previous_status``.

    The row is locked and the segment validated BEFORE the status changes, so a bad filter leaves
    the campaign untouched and two concurrent "send" clicks can't both pass.

    Raises:
        CampaignNotFound: unknown id or another business's campaign (same 404).
        InvalidCampaignState: not draft/scheduled (already sending/completed/failed).
        InvalidSegmentFilter: the filter has keys/values we don't understand.
    """
    campaign = await db.scalar(
        select(Campaign).where(Campaign.id == campaign_id, Campaign.business_id == business_id).with_for_update()
    )
    if campaign is None:
        raise CampaignNotFound()
    if campaign.status not in STARTABLE:
        raise InvalidCampaignState(f"Only draft or scheduled campaigns can be sent (this one is {campaign.status.value})")
    segment.validate_segment_filter(campaign.segment_filter)
    previous = campaign.status
    campaign.status = CampaignStatus.SENDING
    await db.flush()
    return campaign, previous


async def count_accepted(db: AsyncSession, campaign_id: uuid.UUID) -> int:
    """Messages of this campaign that Telegram accepted, counted from the log (so a re-run can't double count)."""
    return int(
        await db.scalar(
            select(func.count(MessageLog.id)).where(
                MessageLog.source_type == SourceType.CAMPAIGN,
                MessageLog.source_id == campaign_id,
                MessageLog.status.in_((MessageStatus.SENT, MessageStatus.DELIVERED)),
            )
        )
        or 0
    )


async def mark_failed(db: AsyncSession, campaign_id: uuid.UUID) -> None:
    """Last resort after an unexpected crash: don't leave the campaign stuck in ``sending`` forever."""
    await db.execute(
        update(Campaign)
        .where(Campaign.id == campaign_id, Campaign.status == CampaignStatus.SENDING)
        .values(status=CampaignStatus.FAILED)
    )
    await db.commit()


async def _already_logged(db: AsyncSession, campaign_id: uuid.UUID) -> set[uuid.UUID]:
    """Clients that already have a log row for this campaign: a re-run must not message them twice."""
    rows = await db.scalars(
        select(MessageLog.client_id).where(
            MessageLog.source_type == SourceType.CAMPAIGN,
            MessageLog.source_id == campaign_id,
            MessageLog.client_id.is_not(None),
        )
    )
    return {client_id for client_id in rows if client_id is not None}


def render_message(text: str, promo_code: str) -> str:
    """Put ``promo_code`` into the campaign text.

    ``{promo_code}`` is replaced when present, otherwise ``\\n\\nТвой промокод: <code>`` is appended.
    Plain ``str.replace`` (not ``str.format``): a text with other braces, e.g. ``{first_name}``, must not crash.
    """
    if PROMO_PLACEHOLDER in text:
        return text.replace(PROMO_PLACEHOLDER, promo_code)
    return f"{text}\n\nТвой промокод: {promo_code}"


async def _create_pending_log(
    db: AsyncSession, *, business_id: uuid.UUID, client_id: uuid.UUID, campaign_id: uuid.UUID
) -> MessageLog:
    """Insert (and commit) a ``pending`` log row that already owns a promo code unique inside the business.

    The code is committed BEFORE the network call because it has to be in the message text. A collision
    with an existing code of the same business (partial unique index) just draws a new one.
    """
    for _ in range(_MAX_PROMO_ATTEMPTS):
        log = MessageLog(
            business_id=business_id,
            client_id=client_id,
            source_type=SourceType.CAMPAIGN,
            source_id=campaign_id,
            status=MessageStatus.PENDING,
            sent_at=utcnow(),
            promo_code=random_code(PROMO_CODE_LENGTH),
        )
        try:
            async with db.begin_nested():  # a failed insert must not poison the surrounding transaction
                db.add(log)
                await db.flush()
        except IntegrityError as exc:
            if "promo_code" in str(exc.orig):
                continue
            raise
        await db.commit()
        return log
    raise RuntimeError("Could not generate a unique promo code")  # business has used (almost) every 4-char code


async def _claim(db: AsyncSession, campaign_id: uuid.UUID) -> Campaign | None:
    """Lock the campaign for the delivery loop; ``None`` unless it is in ``sending``.

    Celery is at-least-once: a duplicate task finds the campaign already finished and stops here.
    """
    campaign = await db.scalar(select(Campaign).where(Campaign.id == campaign_id).with_for_update())
    if campaign is None or campaign.status is not CampaignStatus.SENDING:
        return None
    return campaign


async def deliver_campaign(
    db: AsyncSession, campaign_id: uuid.UUID, *, sender: Sender = telegram_client.send_message
) -> dict[str, Any]:
    """Send the campaign to its segment and record every attempt in ``message_logs``.

    * clients without ``telegram_id`` are skipped (counted, not logged: nothing was attempted);
    * a ``pending`` log row is committed BEFORE each send, so a crash can't cause a double send on re-run;
    * ``sent_count`` and ``delivered_count`` both equal "accepted by Telegram": the Bot API gives no
      delivery receipts, so acceptance is the strongest signal available;
    * the campaign ends ``completed`` unless attempts failed and NOTHING was accepted (``failed``).
      Users who blocked the bot are a normal outcome, not a failure.

    Returns a summary dict (also the Celery task result).
    """
    campaign = await _claim(db, campaign_id)
    if campaign is None:
        return {"campaign_id": str(campaign_id), "status": "skipped", "reason": "not in 'sending' state"}

    business_id, text = campaign.business_id, campaign.message_text
    try:
        clients = list(await db.scalars(segment.segment_query(business_id, campaign.segment_filter)))
    except Exception:
        campaign.status = CampaignStatus.FAILED
        await db.commit()
        logger.exception("campaign %s: segment could not be resolved", campaign_id)
        return {"campaign_id": str(campaign_id), "status": "failed", "reason": "invalid segment"}
    await db.commit()  # release the row lock; the loop below commits per message

    done = await _already_logged(db, campaign_id)
    stats = {"targeted": len(clients), "no_telegram_id": 0, "already_sent": 0, "sent": 0, "blocked": 0, "failed": 0}
    first_error: str | None = None

    async with httpx.AsyncClient() as http:
        for client in clients:
            if client.telegram_id is None:
                stats["no_telegram_id"] += 1
                continue
            if client.id in done:
                stats["already_sent"] += 1
                continue

            log = await _create_pending_log(db, business_id=business_id, client_id=client.id, campaign_id=campaign_id)
            assert log.promo_code is not None

            result = await sender(http, client.telegram_id, render_message(text, log.promo_code))
            log.status = _OUTCOME_TO_STATUS[result.outcome]
            log.telegram_message_id = result.message_id
            log.sent_at = utcnow()
            if result.outcome is not SendOutcome.SENT:
                log.promo_code = None  # the client never received it, so it must not be redeemable
            stats[result.outcome.value] += 1
            if result.outcome is SendOutcome.FAILED and first_error is None:
                first_error = result.error
            if result.outcome is not SendOutcome.SENT:
                logger.warning(
                    "campaign %s: client %s -> %s (%s)", campaign_id, client.id, result.outcome.value, result.error
                )
            await db.commit()
            if settings.TELEGRAM_SEND_DELAY:
                await asyncio.sleep(settings.TELEGRAM_SEND_DELAY)

    return await _finish(db, campaign_id, stats, first_error)


async def _finish(
    db: AsyncSession, campaign_id: uuid.UUID, stats: dict[str, int], first_error: str | None
) -> dict[str, Any]:
    """Write the counters and the final status in one statement."""
    accepted = await count_accepted(db, campaign_id)
    final = CampaignStatus.FAILED if stats["failed"] > 0 and accepted == 0 else CampaignStatus.COMPLETED
    await db.execute(
        update(Campaign)
        .where(Campaign.id == campaign_id)
        .values(status=final, sent_count=accepted, delivered_count=accepted)
    )
    await db.commit()
    logger.info("campaign %s finished: %s %s", campaign_id, final.value, stats)
    return {"campaign_id": str(campaign_id), "status": final.value, "accepted": accepted, "first_error": first_error, **stats}

