"""Subscription expiry notices: who is in which window, and the text they get.

One message per owner per run. The three windows from the brief overlap (a subscription expiring in half a day
falls into all of them), so each owner gets only the notice of the closest window:

* already ended (expired within the last day) -> "Подписка истекла"
* ends within the next day                    -> "Подписка истекает завтра"
* ends within the next three days             -> "Подписка истекает через 3 дня"
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.business import Business, Tariff
from app.models.user import User, UserRole


class NoticeKind(str, Enum):
    EXPIRING_3_DAYS = "expiring_3_days"
    EXPIRING_TOMORROW = "expiring_tomorrow"
    EXPIRED = "expired"


NOTICE_TEXT: dict[NoticeKind, str] = {
    NoticeKind.EXPIRING_3_DAYS: "⚠️ Подписка истекает через 3 дня. Продлите, чтобы не потерять доступ.",
    NoticeKind.EXPIRING_TOMORROW: "🔴 Подписка истекает завтра! Продлите сейчас.",
    NoticeKind.EXPIRED: "❌ Подписка истекла. Функции CRM недоступны. Продлите тариф.",
}


@dataclass(frozen=True, slots=True)
class Notice:
    telegram_id: int
    kind: NoticeKind


def classify(expires_at: datetime, now: datetime) -> NoticeKind | None:
    """Which notice (if any) a subscription ending at ``expires_at`` gets at ``now``."""
    if now - timedelta(days=1) <= expires_at <= now:
        return NoticeKind.EXPIRED
    if now < expires_at <= now + timedelta(days=1):
        return NoticeKind.EXPIRING_TOMORROW
    if now + timedelta(days=1) < expires_at <= now + timedelta(days=3):
        return NoticeKind.EXPIRING_3_DAYS
    return None


async def collect_notices(db: AsyncSession, now: datetime) -> list[Notice]:
    """Owners of paid businesses whose subscription falls in one of the windows, one notice each."""
    rows = await db.execute(
        select(User.telegram_id, Business.tariff_expires_at)
        .join(Business, Business.id == User.business_id)
        .where(
            User.role == UserRole.BUSINESS_OWNER,
            User.is_active.is_(True),
            Business.is_active.is_(True),
            Business.tariff != Tariff.FREE,
            Business.tariff_expires_at.is_not(None),
            Business.tariff_expires_at >= now - timedelta(days=1),
            Business.tariff_expires_at <= now + timedelta(days=3),
        )
        .order_by(User.telegram_id)
    )
    notices: list[Notice] = []
    for telegram_id, expires_at in rows:
        kind = classify(expires_at, now)
        if kind is not None:
            notices.append(Notice(telegram_id=telegram_id, kind=kind))
    return notices
