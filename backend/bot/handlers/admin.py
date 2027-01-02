"""/broadcast: an admin sends one message to every business owner with an active paid subscription.

Usage: ``/broadcast <text>``. The text is queued as a Celery task (``broadcast.send_broadcast``); the admin gets the
report (sent / errors with Telegram ids) when the task finishes.
"""

from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message
from app.core.config import settings as backend_settings
from app.tasks.broadcast_tasks import send_broadcast

router = Router(name="admin")

ACCESS_DENIED = "Доступ запрещён"
USAGE = "Использование: /broadcast <текст сообщения>"


def is_admin(telegram_id: int) -> bool:
    """True for ids in ``ADMIN_IDS`` and for the single ``TELEGRAM_ADMIN_ID``. 0 is never an admin."""
    admins = set(backend_settings.ADMIN_IDS)
    if backend_settings.TELEGRAM_ADMIN_ID > 0:
        admins.add(backend_settings.TELEGRAM_ADMIN_ID)
    return telegram_id in admins


@router.message(Command("broadcast"))
async def broadcast(message: Message, command: CommandObject) -> None:
    """``/broadcast <text>``: queue the broadcast for every paid business owner."""
    if message.from_user is None or not is_admin(message.from_user.id):
        await message.answer(ACCESS_DENIED)
        return
    text = (command.args or "").strip()
    if not text:
        await message.answer(USAGE)
        return
    send_broadcast.delay(text, message.from_user.id)
    await message.answer("Рассылка запущена. Отчёт придёт, когда она закончится.")
