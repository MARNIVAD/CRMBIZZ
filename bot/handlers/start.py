"""/start handler: links a Telegram customer to the business whose deep link they opened.

Deep link format: ``/start b_<business_id>``. Without a valid business the customer still gets the greeting
and the app button, just without a business name.
"""

from __future__ import annotations

import uuid

from aiogram import Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select

from app.core.database import async_session_factory
from app.models.business import Business
from app.core.exceptions import ClientAlreadyExists, QrRegistrationClosed
from app.services.client_service import register_telegram_client
from bot.config import settings

router = Router(name="start")

BUSINESS_PREFIX = "b_"


def parse_business_id(payload: str | None) -> uuid.UUID | None:
    """``b_<uuid>`` -> UUID, anything else (empty, other prefix, not a UUID) -> None."""
    if not payload or not payload.startswith(BUSINESS_PREFIX):
        return None
    try:
        return uuid.UUID(payload[len(BUSINESS_PREFIX) :])
    except ValueError:
        return None


def app_keyboard() -> InlineKeyboardMarkup:
    """The single "Открыть приложение" button."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Открыть приложение", url=settings.MINI_APP_URL)]]
    )


@router.message(CommandStart(deep_link=True))
async def start_with_link(message: Message, command: CommandObject) -> None:
    """``/start b_<business_id>``: link the customer to the business and greet them."""
    if message.from_user is None:
        return
    business_id = parse_business_id(command.args)
    if business_id is None:
        await _greet_generic(message)
        return

    async with async_session_factory() as session:
        business = await session.scalar(select(Business).where(Business.id == business_id))
        if business is None or not business.is_active:
            await session.rollback()
            await _greet_generic(message)
            return
        user = message.from_user
        try:
            await register_telegram_client(
                session,
                business,
                telegram_id=user.id,
                first_name=user.first_name or "Клиент",
                last_name=user.last_name,
            )
        except (QrRegistrationClosed, ClientAlreadyExists):
            # The business is full on its tariff, or a concurrent /start won the race: the customer still gets an answer.
            await session.rollback()
            await _greet_generic(message)
            return
        await session.commit()

    await message.answer(
        f"Добро пожаловать! Вы перешли по ссылке бизнеса {business.name}. "
        "Нажмите кнопку ниже, чтобы открыть приложение.",
        reply_markup=app_keyboard(),
    )


@router.message(CommandStart())
async def start_plain(message: Message) -> None:
    """Plain ``/start`` (no deep-link parameter)."""
    await _greet_generic(message)


async def _greet_generic(message: Message) -> None:
    await message.answer(
        "Добро пожаловать! Нажмите кнопку ниже, чтобы открыть приложение.",
        reply_markup=app_keyboard(),
    )
