"""Bot onboarding: the owner gets the guide once (with an open-CRM web_app button); clients are unchanged.

The handler is called directly with a fake message that records the reply, so no Telegram network is used.
The DB tests need PostgreSQL (see conftest.py) and write only to the test database.
"""

from __future__ import annotations

import random
import uuid
from types import SimpleNamespace
from typing import Any

from aiogram.filters import CommandObject
from aiogram.types import WebAppInfo

from bot.config import settings as bot_settings
from bot.handlers.start import ONBOARDING_TEXT, start_plain, start_with_link
from tests.promo_helpers import API, make_owner, needs_db


class FakeMessage:
    """What the handlers use from aiogram's Message: the sender and an ``answer`` that records the reply."""

    def __init__(self, telegram_id: int) -> None:
        self.from_user = SimpleNamespace(id=telegram_id, first_name="Иван", last_name=None)
        self.sent: list[dict[str, Any]] = []

    async def answer(self, text: str, reply_markup: Any = None) -> None:
        self.sent.append({"text": text, "reply_markup": reply_markup})


def _web_app_button(message: FakeMessage) -> Any:
    return message.sent[0]["reply_markup"].inline_keyboard[0][0]


async def _owner_headers_and_telegram_id(http) -> tuple[dict[str, str], int]:  # type: ignore[no-untyped-def]
    headers = await make_owner(http)
    return headers, int(headers["X-Debug-Telegram-Id"])


@needs_db
async def test_owner_first_start_gets_guide_with_web_app_button_once(http) -> None:  # type: ignore[no-untyped-def]
    from sqlalchemy import select

    from app.core.database import async_session_factory
    from app.models.user import User

    _, telegram_id = await _owner_headers_and_telegram_id(http)

    first = FakeMessage(telegram_id)
    await start_plain(first)  # type: ignore[arg-type]
    assert len(first.sent) == 1
    assert first.sent[0]["text"] == ONBOARDING_TEXT
    button = _web_app_button(first)
    assert button.text == "Открыть CRM"
    assert isinstance(button.web_app, WebAppInfo)
    assert button.web_app.url == bot_settings.MINI_APP_URL

    async with async_session_factory() as session:
        owner = await session.scalar(select(User).where(User.telegram_id == telegram_id))
    assert owner is not None and owner.is_first_launch is False

    # The second /start gets the ordinary greeting, not the guide again.
    second = FakeMessage(telegram_id)
    await start_plain(second)  # type: ignore[arg-type]
    assert len(second.sent) == 1
    assert second.sent[0]["text"] == "Добро пожаловать! Нажмите кнопку ниже, чтобы открыть приложение."
    assert second.sent[0]["text"] != ONBOARDING_TEXT
    assert isinstance(_web_app_button(second).web_app, WebAppInfo)


@needs_db
async def test_client_deep_link_keeps_business_greeting(http) -> None:  # type: ignore[no-untyped-def]
    from sqlalchemy import select

    from app.core.database import async_session_factory
    from app.models.business import Business

    headers, _ = await _owner_headers_and_telegram_id(http)
    business = (await http.get(f"{API}/businesses/me", headers=headers)).json()
    business_id = uuid.UUID(business["id"])

    client_tg = random.randint(10**9, 10**10)
    message = FakeMessage(client_tg)
    await start_with_link(message, CommandObject(prefix="/", command="start", args=f"b_{business_id}"))  # type: ignore[arg-type]

    async with async_session_factory() as session:
        name = await session.scalar(select(Business.name).where(Business.id == business_id))
    assert message.sent[0]["text"] == (
        f"Добро пожаловать! Вы перешли по ссылке бизнеса {name}. "
        "Нажмите кнопку ниже, чтобы открыть приложение."
    )
    assert ONBOARDING_TEXT not in message.sent[0]["text"]


@needs_db
async def test_plain_start_from_unknown_account_gets_generic_greeting() -> None:
    message = FakeMessage(random.randint(10**9, 10**10))
    await start_plain(message)  # type: ignore[arg-type]
    assert message.sent[0]["text"] == "Добро пожаловать! Нажмите кнопку ниже, чтобы открыть приложение."
    assert ONBOARDING_TEXT not in message.sent[0]["text"]
