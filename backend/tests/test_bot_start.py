"""Telegram bot /start: a deep link links the customer to the business, and the greeting is sent.

The update is emulated with real aiogram objects and the handler is called directly, so the test does not
need Telegram's network. The DB tests need PostgreSQL (see conftest.py), and writes go to TEST_DATABASE_URL only.
"""

from __future__ import annotations

import random
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from aiogram.filters import CommandObject
from aiogram.types import WebAppInfo

from bot.handlers.start import app_keyboard, parse_business_id, start_plain, start_with_link
from tests.promo_helpers import API, make_owner, needs_db


class FakeMessage:
    """The part of aiogram's Message the handlers use: sender and an ``answer`` that records what was sent."""

    def __init__(self, telegram_id: int, first_name: str = "Анна", last_name: str | None = "Иванова") -> None:
        self.from_user = SimpleNamespace(id=telegram_id, first_name=first_name, last_name=last_name)
        self.sent: list[dict[str, Any]] = []

    async def answer(self, text: str, reply_markup: Any = None) -> None:
        self.sent.append({"text": text, "reply_markup": reply_markup})


def test_parse_business_id_accepts_only_b_uuid() -> None:
    business_id = uuid.uuid4()
    assert parse_business_id(f"b_{business_id}") == business_id
    assert parse_business_id(None) is None
    assert parse_business_id("") is None
    assert parse_business_id(f"x_{business_id}") is None
    assert parse_business_id("b_not-a-uuid") is None


def test_app_button_opens_mini_app_as_web_app() -> None:
    button = app_keyboard().inline_keyboard[0][0]
    assert button.text == "Открыть приложение"
    assert isinstance(button.web_app, WebAppInfo)
    assert button.web_app.url == "https://crmbizz.ru"
    assert button.url is None


@pytest.fixture
async def business_id() -> uuid.UUID:
    """A real business in the test database, created through the API (same path as production)."""
    from app.core.database import engine
    from app.main import app
    import httpx

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as http:
        headers = await make_owner(http)
        business = (await http.get(f"{API}/businesses/me", headers=headers)).json()
    yield uuid.UUID(business["id"])
    await engine.dispose()  # pooled connections belong to this test's event loop


@needs_db
async def test_start_with_deep_link_links_customer_and_greets_with_business_name(business_id: uuid.UUID) -> None:
    from sqlalchemy import select

    from app.core.database import async_session_factory
    from app.models.business import Business
    from app.models.client import Client

    telegram_id = random.randint(10**9, 10**10)
    message = FakeMessage(telegram_id)

    await start_with_link(message, CommandObject(prefix="/", command="start", args=f"b_{business_id}"))  # type: ignore[arg-type]

    async with async_session_factory() as session:
        business = await session.scalar(select(Business).where(Business.id == business_id))
        client = await session.scalar(
            select(Client).where(Client.business_id == business_id, Client.telegram_id == telegram_id)
        )
    assert business is not None and client is not None
    assert client.first_name == "Анна" and client.source == "qr_registration"

    assert len(message.sent) == 1
    sent = message.sent[0]
    assert sent["text"] == (
        f"Добро пожаловать! Вы перешли по ссылке бизнеса {business.name}. "
        "Нажмите кнопку ниже, чтобы открыть приложение."
    )
    assert sent["reply_markup"].inline_keyboard[0][0].web_app.url == "https://crmbizz.ru"


@needs_db
async def test_second_start_does_not_duplicate_the_customer(business_id: uuid.UUID) -> None:
    from sqlalchemy import func, select

    from app.core.database import async_session_factory
    from app.models.client import Client

    telegram_id = random.randint(10**9, 10**10)
    command = CommandObject(prefix="/", command="start", args=f"b_{business_id}")
    await start_with_link(FakeMessage(telegram_id), command)  # type: ignore[arg-type]
    await start_with_link(FakeMessage(telegram_id, first_name="Анна Новая"), command)  # type: ignore[arg-type]

    async with async_session_factory() as session:
        count = await session.scalar(
            select(func.count()).select_from(Client).where(
                Client.business_id == business_id, Client.telegram_id == telegram_id
            )
        )
        name = await session.scalar(
            select(Client.first_name).where(Client.business_id == business_id, Client.telegram_id == telegram_id)
        )
    assert count == 1 and name == "Анна Новая"  # one customer, name refreshed


@needs_db
async def test_unknown_business_gets_generic_greeting_and_no_customer(business_id: uuid.UUID) -> None:
    from sqlalchemy import func, select

    from app.core.database import async_session_factory
    from app.models.client import Client

    telegram_id = random.randint(10**9, 10**10)
    message = FakeMessage(telegram_id)
    await start_with_link(message, CommandObject(prefix="/", command="start", args=f"b_{uuid.uuid4()}"))  # type: ignore[arg-type]

    assert message.sent[0]["text"] == "Добро пожаловать! Нажмите кнопку ниже, чтобы открыть приложение."
    async with async_session_factory() as session:
        count = await session.scalar(select(func.count()).select_from(Client).where(Client.telegram_id == telegram_id))
    assert count == 0


@needs_db
async def test_plain_start_gets_generic_greeting() -> None:
    message = FakeMessage(random.randint(10**9, 10**10))
    await start_plain(message)  # type: ignore[arg-type]
    assert message.sent[0]["text"] == "Добро пожаловать! Нажмите кнопку ниже, чтобы открыть приложение."
