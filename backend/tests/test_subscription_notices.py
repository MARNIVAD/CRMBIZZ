"""Subscription expiry notices: window classification (pure), owner selection and the task (PostgreSQL).

The DB tests need PostgreSQL (see conftest.py) and write to TEST_DATABASE_URL only.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.core.config import settings
from app.models.business import Business, Tariff
from app.services import subscription_notice
from app.services.subscription_notice import NOTICE_TEXT, NoticeKind, classify
from app.services.telegram_client import SendOutcome, SendResult
from tests.promo_helpers import needs_db

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("offset", "kind"),
    [
        (timedelta(days=2), NoticeKind.EXPIRING_3_DAYS),
        (timedelta(days=3), NoticeKind.EXPIRING_3_DAYS),
        (timedelta(hours=12), NoticeKind.EXPIRING_TOMORROW),
        (timedelta(days=1), NoticeKind.EXPIRING_TOMORROW),
        (timedelta(seconds=1), NoticeKind.EXPIRING_TOMORROW),
        (timedelta(0), NoticeKind.EXPIRED),
        (-timedelta(hours=12), NoticeKind.EXPIRED),
        (-timedelta(days=1), NoticeKind.EXPIRED),
        (timedelta(days=4), None),  # too early to warn
        (-timedelta(days=2), None),  # ended long ago: nothing more to say
    ],
)
def test_classify_picks_the_closest_window(offset: timedelta, kind: NoticeKind | None) -> None:
    assert classify(NOW + offset, NOW) is kind


def test_every_notice_has_text() -> None:
    assert set(NOTICE_TEXT) == set(NoticeKind)
    assert NOTICE_TEXT[NoticeKind.EXPIRED].startswith("❌")
    assert NOTICE_TEXT[NoticeKind.EXPIRING_TOMORROW].startswith("🔴")
    assert NOTICE_TEXT[NoticeKind.EXPIRING_3_DAYS].startswith("⚠️")


@needs_db
async def test_collect_notices_selects_only_owners_in_a_window() -> None:
    from app.core.database import async_session_factory
    from app.models.user import User, UserRole

    base = random.randint(9 * 10**9, 10**10)
    cases = {
        "soon": (Tariff.START, timedelta(days=2), NoticeKind.EXPIRING_3_DAYS),
        "tomorrow": (Tariff.BUSINESS, timedelta(hours=10), NoticeKind.EXPIRING_TOMORROW),
        "just_ended": (Tariff.START, -timedelta(hours=5), NoticeKind.EXPIRED),
        "far": (Tariff.START, timedelta(days=20), None),
        "long_ago": (Tariff.START, -timedelta(days=10), None),
        "free": (Tariff.FREE, None, None),
    }
    ids = {name: base + i for i, name in enumerate(cases)}
    real_now = datetime.now(UTC)
    async with async_session_factory() as session:
        for name, (tariff, offset, _) in cases.items():
            business = Business(
                owner_telegram_id=ids[name],
                name=name,
                tariff=tariff,
                tariff_expires_at=None if offset is None else real_now + offset,
            )
            session.add(business)
            await session.flush()
            session.add(User(telegram_id=ids[name], role=UserRole.BUSINESS_OWNER, business_id=business.id))
        await session.commit()

    async with async_session_factory() as session:
        notices = await subscription_notice.collect_notices(session, real_now)

    mine = {n.telegram_id: n.kind for n in notices if n.telegram_id in ids.values()}
    expected = {ids[name]: kind for name, (_, _, kind) in cases.items() if kind is not None}
    assert mine == expected


@needs_db
async def test_task_sends_one_notice_per_owner_and_counts_outcomes(monkeypatch: pytest.MonkeyPatch) -> None:
    """The task reports the send outcomes; blocked and failed users do not stop the run."""
    from app.tasks import subscription_tasks

    async def fake_collect(_db: Any, _now: datetime) -> list[subscription_notice.Notice]:
        return [
            subscription_notice.Notice(1, NoticeKind.EXPIRING_3_DAYS),
            subscription_notice.Notice(2, NoticeKind.EXPIRED),
            subscription_notice.Notice(3, NoticeKind.EXPIRING_TOMORROW),
        ]

    outcomes = {1: SendOutcome.SENT, 2: SendOutcome.BLOCKED, 3: SendOutcome.FAILED}
    sent: list[tuple[int, str]] = []

    async def sender(_http: Any, chat_id: int, text: str) -> SendResult:
        sent.append((chat_id, text))
        return SendResult(outcomes[chat_id])

    monkeypatch.setattr(subscription_notice, "collect_notices", fake_collect)
    monkeypatch.setattr(subscription_tasks, "default_sender", sender)
    monkeypatch.setattr(settings, "BROADCAST_SEND_DELAY", 0)

    result = await subscription_tasks._run()

    assert result == {"targeted": 3, "sent": 1, "blocked": 1, "failed": 1}
    assert sent == [
        (1, NOTICE_TEXT[NoticeKind.EXPIRING_3_DAYS]),
        (2, NOTICE_TEXT[NoticeKind.EXPIRED]),
        (3, NOTICE_TEXT[NoticeKind.EXPIRING_TOMORROW]),
    ]


def test_schedule_runs_daily_at_ten_utc() -> None:
    from app.tasks.celery_app import celery_app

    entry = celery_app.conf.beat_schedule["check-expiring-subscriptions-daily"]
    assert entry["task"] == "subscription.check_expiring_subscriptions"
    # 07:00 UTC is 10:00 in Moscow (UTC+3), the time the owners asked for.
    assert entry["schedule"].hour == {7}
    assert entry["schedule"].minute == {0}
