"""Broadcast to every business owner with an active paid subscription (admin ``/broadcast``).

The recipient rule is the one the rest of the app uses: ``effective_tariff`` (a paid plan that has not expired).
Sending goes through ``telegram_client.send_message``, the same Bot API client as the campaigns, so a user who
blocked the bot (403) is classified as ``blocked`` rather than as an error.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.business import Business, Tariff
from app.models.user import User, UserRole
from app.services.client_service import effective_tariff
from app.services.telegram_client import SendOutcome, SendResult
from app.services.telegram_client import send_message as default_sender

logger = logging.getLogger(__name__)

Sender = Callable[[httpx.AsyncClient, int, str], Awaitable[SendResult]]


@dataclass
class BroadcastReport:
    """Outcome of one broadcast: who got it, who did not (and why, in short)."""

    sent: list[int] = field(default_factory=list)
    blocked: list[int] = field(default_factory=list)
    failed: list[int] = field(default_factory=list)

    @property
    def errors(self) -> list[int]:
        """Recipients who did not get the message: blocked the bot, or a failed attempt."""
        return [*self.blocked, *self.failed]


async def paid_owner_telegram_ids(db: AsyncSession) -> list[int]:
    """Telegram ids of business owners whose business has a paid tariff in force right now."""
    rows = await db.execute(
        select(User.telegram_id, Business)
        .join(Business, Business.id == User.business_id)
        .where(User.role == UserRole.BUSINESS_OWNER, User.is_active.is_(True), Business.is_active.is_(True))
        .order_by(User.telegram_id)
    )
    return [telegram_id for telegram_id, business in rows if effective_tariff(business) is not Tariff.FREE]


async def send_broadcast(
    db: AsyncSession, message_text: str, *, sender: Sender = default_sender
) -> BroadcastReport:
    """Send ``message_text`` to every paid business owner, rate-limited, and report the outcome per recipient.

    One failed message never stops the broadcast: every outcome is recorded and the loop moves on.
    """
    recipients = await paid_owner_telegram_ids(db)
    report = BroadcastReport()

    async with httpx.AsyncClient() as http:
        for telegram_id in recipients:
            result = await sender(http, telegram_id, message_text)
            if result.outcome is SendOutcome.SENT:
                report.sent.append(telegram_id)
            elif result.outcome is SendOutcome.BLOCKED:
                report.blocked.append(telegram_id)
                logger.info("broadcast: user %s blocked the bot (%s)", telegram_id, result.error)
            else:
                report.failed.append(telegram_id)
                logger.warning("broadcast: user %s failed (%s)", telegram_id, result.error)
            await asyncio.sleep(settings.BROADCAST_SEND_DELAY)

    logger.info(
        "broadcast finished: recipients=%d sent=%d blocked=%d failed=%d",
        len(recipients),
        len(report.sent),
        len(report.blocked),
        len(report.failed),
    )
    return report


def format_report(report: BroadcastReport) -> str:
    """Admin-facing summary: counts plus the ids of everyone who did not get the message."""
    text = f"Отправлено: {len(report.sent)}, Ошибок: {len(report.errors)}"
    if report.errors:
        text += f" ({', '.join(str(telegram_id) for telegram_id in report.errors)})"
    return text
