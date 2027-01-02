"""Bot entry point: long polling.

Run from the repository root:  python -m bot.main   (needs TELEGRAM_BOT_TOKEN in backend/.env)
"""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from app.core.config import settings as backend_settings

from bot.config import settings
from bot.handlers import admin, start


async def main() -> None:
    logging.basicConfig(level=backend_settings.LOG_LEVEL)
    bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(start.router)
    dp.include_router(admin.router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
