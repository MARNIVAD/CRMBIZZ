"""Subscription expiry notices: a daily Celery task (Beat, 10:00 UTC) messages owners whose plan is about to end."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.core.config import settings
from app.core.database import task_session
from app.models.base import utcnow
from app.services import subscription_notice
from app.services.subscription_notice import NOTICE_TEXT
from app.services.telegram_client import SendOutcome, SendResult
from app.services.telegram_client import send_message as default_sender
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _run() -> dict[str, Any]:
    now = utcnow()
    async with task_session() as session:
        notices = await subscription_notice.collect_notices(session, now)

    counts = {"sent": 0, "blocked": 0, "failed": 0}
    async with httpx.AsyncClient() as http:
        for notice in notices:
            result: SendResult = await default_sender(http, notice.telegram_id, NOTICE_TEXT[notice.kind])
            if result.outcome is SendOutcome.SENT:
                counts["sent"] += 1
                logger.info("subscription notice %s sent to %s", notice.kind.value, notice.telegram_id)
            elif result.outcome is SendOutcome.BLOCKED:
                counts["blocked"] += 1
                logger.info("subscription notice %s: user %s blocked the bot", notice.kind.value, notice.telegram_id)
            else:
                counts["failed"] += 1
                logger.warning(
                    "subscription notice %s to %s failed: %s", notice.kind.value, notice.telegram_id, result.error
                )
            await asyncio.sleep(settings.BROADCAST_SEND_DELAY)
    return {"targeted": len(notices), **counts}


@celery_app.task(name="subscription.check_expiring_subscriptions")
def check_expiring_subscriptions() -> dict[str, Any]:
    """Notify owners whose subscription has ended in the last day or ends within three days."""
    result = asyncio.run(_run())
    logger.info("check_expiring_subscriptions: %s", result)
    return result
