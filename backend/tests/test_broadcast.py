"""Admin /broadcast: admin check, recipient selection (paid tariff in force), per-recipient report.

The admin check, the report formatting and the send loop need no database. Recipient selection needs PostgreSQL
(see conftest.py), and writes go to TEST_DATABASE_URL only.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from app.core.config import settings
from app.services import broadcast_service
from app.services.broadcast_service import BroadcastReport, format_report
from app.services.telegram_client import SendOutcome, SendResult

from bot.handlers.admin import ACCESS_DENIED, broadcast, is_admin
from tests.promo_helpers import needs_db


class FakeMessage:
    """The part of aiogram's Message the handler uses: the sender and an ``answer`` that records replies."""

    def __init__(self, telegram_id: int) -> None:
        self.from_user = SimpleNamespace(id=telegram_id)
        self.sent: list[str] = []

    async def answer(self, text: str, reply_markup: Any = None) -> None:
        self.sent.append(text)


def _command(args: str | None) -> SimpleNamespace:
    return SimpleNamespace(args=args)


@pytest.fixture
def admins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "ADMIN_IDS", [7001, 7002])
    monkeypatch.setattr(settings, "TELEGRAM_ADMIN_ID", 7003)


@pytest.fixture
def queued(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int]]:
    """Records what the handler would put on the Celery queue, instead of talking to a broker."""
    calls: list[tuple[str, int]] = []
    monkeypatch.setattr(
        "bot.handlers.admin.send_broadcast",
        SimpleNamespace(delay=lambda text, admin: calls.append((text, admin))),
    )
    return calls


def test_is_admin_accepts_both_sources(admins: None) -> None:
    assert is_admin(7001)
    assert is_admin(7002)
    assert is_admin(7003)


def test_is_admin_rejects_others(admins: None) -> None:
    assert not is_admin(8888)
    assert not is_admin(0)


def test_is_admin_zero_is_nobody(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "ADMIN_IDS", [])
    monkeypatch.setattr(settings, "TELEGRAM_ADMIN_ID", 0)
    assert not is_admin(0)
    assert not is_admin(7001)


async def test_non_admin_gets_access_denied_and_nothing_is_queued(admins: None, queued: list[tuple[str, int]]) -> None:
    message = FakeMessage(telegram_id=8888)
    await broadcast(message, _command("hello"))  # type: ignore[arg-type]
    assert message.sent == [ACCESS_DENIED]
    assert queued == []


async def test_admin_without_text_gets_usage_and_nothing_is_queued(admins: None, queued: list[tuple[str, int]]) -> None:
    message = FakeMessage(telegram_id=7001)
    await broadcast(message, _command(None))  # type: ignore[arg-type]
    assert queued == []
    assert len(message.sent) == 1
    assert "Использование" in message.sent[0]


async def test_admin_text_is_queued_with_admin_id(admins: None, queued: list[tuple[str, int]]) -> None:
    message = FakeMessage(telegram_id=7002)
    await broadcast(message, _command("  Новая функция!  "))  # type: ignore[arg-type]
    assert queued == [("Новая функция!", 7002)]


def test_format_report_lists_error_ids() -> None:
    report = BroadcastReport(sent=[1, 2, 3], blocked=[10], failed=[20])
    assert format_report(report) == "Отправлено: 3, Ошибок: 2 (10, 20)"


def test_format_report_without_errors() -> None:
    assert format_report(BroadcastReport(sent=[1, 2])) == "Отправлено: 2, Ошибок: 0"


async def test_send_broadcast_continues_after_failures_and_classifies(monkeypatch: pytest.MonkeyPatch) -> None:
    """A blocked user and a failed attempt do not stop the loop; each outcome lands in the right bucket."""
    monkeypatch.setattr(settings, "BROADCAST_SEND_DELAY", 0)
    outcomes = {1: SendOutcome.SENT, 2: SendOutcome.BLOCKED, 3: SendOutcome.FAILED, 4: SendOutcome.SENT}
    attempted: list[int] = []

    async def sender(_http: httpx.AsyncClient, chat_id: int, _text: str) -> SendResult:
        attempted.append(chat_id)
        return SendResult(outcomes[chat_id])

    async def recipients(_db: object) -> list[int]:
        return [1, 2, 3, 4]

    monkeypatch.setattr(broadcast_service, "paid_owner_telegram_ids", recipients)
    report = await broadcast_service.send_broadcast(None, "text", sender=sender)  # type: ignore[arg-type]

    assert attempted == [1, 2, 3, 4]
    assert report.sent == [1, 4]
    assert report.blocked == [2]
    assert report.failed == [3]
    assert report.errors == [2, 3]


@needs_db
async def test_recipients_are_only_owners_with_paid_tariff_in_force() -> None:
    """Only business owners whose paid tariff has not expired are recipients (free, expired, partners are not)."""
    from app.core.database import async_session_factory
    from app.models.business import Business, Tariff
    from app.models.user import User, UserRole

    paid_id, expired_id, free_id, partner_id = (random.randint(9 * 10**9, 10**10) for _ in range(4))
    now = datetime.now(UTC)
    async with async_session_factory() as session:
        paid = Business(owner_telegram_id=paid_id, name="Paid", tariff=Tariff.START, tariff_expires_at=now + timedelta(days=5))
        expired = Business(owner_telegram_id=expired_id, name="Expired", tariff=Tariff.START, tariff_expires_at=now - timedelta(days=1))
        free = Business(owner_telegram_id=free_id, name="Free", tariff=Tariff.FREE)
        session.add_all([paid, expired, free])
        await session.flush()
        session.add_all(
            [
                User(telegram_id=paid_id, role=UserRole.BUSINESS_OWNER, business_id=paid.id),
                User(telegram_id=expired_id, role=UserRole.BUSINESS_OWNER, business_id=expired.id),
                User(telegram_id=free_id, role=UserRole.BUSINESS_OWNER, business_id=free.id),
                User(telegram_id=partner_id, role=UserRole.PARTNER, business_id=None),
            ]
        )
        await session.commit()

    async with async_session_factory() as session:
        recipients = await broadcast_service.paid_owner_telegram_ids(session)

    assert paid_id in recipients
    assert expired_id not in recipients
    assert free_id not in recipients
    assert partner_id not in recipients
