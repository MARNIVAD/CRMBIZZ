"""Retention tasks: campaign delivery is implemented, ``check_triggers`` is still a stub."""

from __future__ import annotations

import asyncio
import logging
from typing import Any
from uuid import UUID

from app.core.database import task_session
from app.services import campaign_service
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)
# httpx logs every request URL at INFO, and a Bot API URL contains the bot token: keep it out of the logs.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


async def _send(campaign_id: UUID) -> dict[str, Any]:
    async with task_session() as session:
        try:
            return await campaign_service.deliver_campaign(session, campaign_id)
        except Exception:
            # Unexpected crash: never leave the campaign stuck in "sending" (re-sending is a manual decision).
            logger.exception("campaign %s: delivery crashed", campaign_id)
            await session.rollback()
            await campaign_service.mark_failed(session, campaign_id)
            raise


@celery_app.task(name="retention.check_triggers")
def check_triggers() -> dict[str, Any]:
    """STUB: will scan active triggers, find matching clients and enqueue messages."""
    logger.info("check_triggers: stub, nothing to do")
    return {"status": "stub", "processed": 0}


@celery_app.task(name="retention.send_campaign")
def send_campaign(campaign_id: str | UUID) -> dict[str, Any]:
    """Send a campaign (status ``sending``) to its segment via the Telegram Bot API.

    Safe to run twice: the campaign is claimed under a row lock, only a campaign still in
    ``sending`` is processed, and clients already logged for it are not messaged again.
    """
    result = asyncio.run(_send(UUID(str(campaign_id))))
    logger.info("send_campaign: %s", result)
    return result
