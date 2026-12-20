"""Broadcast task: sends an admin's message to every paid business owner and reports back to the admin."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.core.database import task_session
from app.services import broadcast_service
from app.services.telegram_client import SendOutcome, SendResult
from app.services.telegram_client import send_message as default_sender
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _notify_admin(admin_telegram_id: int, text: str) -> None:
    """Send the report to the admin through the same Bot API client (never raises)."""
    async with httpx.AsyncClient() as http:
        result: SendResult = await default_sender(http, admin_telegram_id, text)
    if result.outcome is not SendOutcome.SENT:
        logger.warning("broadcast: report to admin %s not delivered (%s)", admin_telegram_id, result.error)


async def _run(message_text: str, admin_telegram_id: int) -> dict[str, Any]:
    async with task_session() as session:
        report = await broadcast_service.send_broadcast(session, message_text)
    await _notify_admin(admin_telegram_id, broadcast_service.format_report(report))
    return {
        "sent": len(report.sent),
        "blocked": len(report.blocked),
        "failed": len(report.failed),
        "error_telegram_ids": report.errors,
    }


@celery_app.task(name="broadcast.send_broadcast")
def send_broadcast(message_text: str, admin_telegram_id: int) -> dict[str, Any]:
    """Send ``message_text`` to every business owner with an active paid subscription, then report to the admin."""
    result = asyncio.run(_run(message_text, admin_telegram_id))
    logger.info("send_broadcast: %s", result)
    return result
