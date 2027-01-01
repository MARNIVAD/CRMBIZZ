"""/start handler: links a Telegram customer to the business whose deep link they opened.

Deep link format: ``/start b_<business_id>``. Without a valid business the customer still gets the greeting
and the app button, just without a business name.
"""

from __future__ import annotations

import uuid

from aiogram import Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo
from sqlalchemy import select

from app.core.database import async_session_factory
from app.models.business import Business
from app.models.user import User, UserRole
from app.core.exceptions import ClientAlreadyExists, QrRegistrationClosed
from app.services.client_service import register_telegram_client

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


# Address of the Mini App for the greeting button. It opens inside Telegram as a web app, not as a plain link.
WEB_APP_URL = "https://crmbizz.ru"


def app_keyboard() -> InlineKeyboardMarkup:
    """The single "Открыть приложение" button: opens the Mini App inside Telegram (web_app)."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Открыть приложение", web_app=WebAppInfo(url=WEB_APP_URL))]]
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
    """Plain ``/start`` (no deep-link parameter).

    A business owner gets the onboarding guide once (``users.is_first_launch``), with a button that opens
    the Mini App. Everyone else gets the generic greeting.
    """
    if message.from_user is None:
        return
    async with async_session_factory() as session:
        owner = await session.scalar(
            select(User).where(User.telegram_id == message.from_user.id, User.role == UserRole.BUSINESS_OWNER)
        )
        if owner is None or not owner.is_first_launch:
            if owner is None:
                await _greet_generic(message)
            else:
                await _greet_owner(message)
            return
        # Send first, then clear the flag: if the send fails the flag stays true and the guide is retried.
        await message.answer(ONBOARDING_TEXT, reply_markup=open_crm_keyboard())
        owner.is_first_launch = False
        await session.commit()


ONBOARDING_TEXT = (
    "👋 Добро пожаловать в CRM_BIZZ!\n"
    "1️⃣ Добавьте первого клиента через Mini App\n"
    "2️⃣ Настройте тариф и рассылки\n"
    "3️⃣ Получайте отчёты и аналитику\n\n"
    "Нажмите кнопку ниже, чтобы открыть приложение:"
)


def open_crm_keyboard() -> InlineKeyboardMarkup:
    """The owner's button: opens the CRM Mini App inside Telegram (web_app), not a plain link."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Открыть CRM", web_app=WebAppInfo(url=WEB_APP_URL))]]
    )


async def _greet_owner(message: Message) -> None:
    """Returning owner: the generic greeting with the app button (no guide)."""
    await message.answer(
        "Добро пожаловать! Нажмите кнопку ниже, чтобы открыть приложение.",
        reply_markup=open_crm_keyboard(),
    )


async def _greet_generic(message: Message) -> None:
    await message.answer(
        "Добро пожаловать! Нажмите кнопку ниже, чтобы открыть приложение.",
        reply_markup=app_keyboard(),
    )
