"""Bot settings. Reads the same ``.env`` as the backend (``backend/.env``), so there is one source of truth."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[1] / "backend" / ".env"


class BotSettings(BaseSettings):
    """Bot-only settings. Database access is taken from the backend settings (``app.core.config``)."""

    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore", case_sensitive=True)

    # The bot token is the backend's TELEGRAM_BOT_TOKEN: one token, one variable.
    TELEGRAM_BOT_TOKEN: str = "your_bot_token"
    # Link to the Mini App opened by the "Открыть приложение" button. Placeholder until the real URL is known.
    MINI_APP_URL: str = "https://t.me/YourBot/app"


settings = BotSettings()
