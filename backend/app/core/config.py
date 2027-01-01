"""Application settings loaded from environment variables / ``.env`` (pydantic-settings)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_DEFAULT_SECRET_KEY = "change-me"
_DEFAULT_STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


class Settings(BaseSettings):
    """Typed application configuration.

    All values can be overridden through environment variables or a ``.env`` file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    # --- General -----------------------------------------------------------
    PROJECT_NAME: str = "CRM_BIZZ Retention API"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "development"  # development | production
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    # Sentry DSN for error monitoring. Empty = Sentry is off (local development, tests).
    SENTRY_DSN: str = ""
    SENTRY_TRACES_SAMPLE_RATE: float = 0.1

    # --- Infrastructure ----------------------------------------------------
    # Required: no default, so a missing variable fails at startup instead of silently using a built-in password.
    DATABASE_URL: str
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str | None = None  # defaults to REDIS_URL
    CELERY_RESULT_BACKEND: str | None = None  # defaults to REDIS_URL

    # --- Telegram / security ----------------------------------------------
    TELEGRAM_BOT_TOKEN: str = "your_bot_token"
    # Username of the bot without "@": builds the business referral link https://t.me/<username>?start=b_<id>.
    TELEGRAM_BOT_USERNAME: str = "YourBot"
    TELEGRAM_ADMIN_ID: int = 0
    # Platform admins allowed to run /broadcast (comma-separated Telegram ids). TELEGRAM_ADMIN_ID is always included.
    ADMIN_IDS: Annotated[list[int], NoDecode] = Field(default_factory=list)
    BROADCAST_SEND_DELAY: float = 0.04  # seconds between broadcast messages (~25 messages/s)
    SECRET_KEY: str = _DEFAULT_SECRET_KEY
    TELEGRAM_INIT_DATA_MAX_AGE: int = 3600  # seconds: initData older than this is refused (replay protection)
    TELEGRAM_API_BASE_URL: str = "https://api.telegram.org"  # overridable for tests / a local Bot API server
    TELEGRAM_SEND_TIMEOUT: float = 10.0  # seconds per sendMessage request
    TELEGRAM_SEND_DELAY: float = 0.05  # pause between messages: Telegram allows ~30 messages/s per bot
    # Allows ``X-Debug-Telegram-Id`` header instead of real initData. NEVER in production.
    AUTH_STUB_ENABLED: bool = True

    # Browser origins allowed to call the API (comma-separated or JSON list). Dev default: the Vite dev server.
    # Production: replace the placeholder with the real Mini App domain.
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:5173"])

    # --- Static files ------------------------------------------------------
    STATIC_DIR: Path = _DEFAULT_STATIC_DIR

    # --- Billing: Sber (SBP / ST00012 payment QR) --------------------------
    SBER_ACCOUNT_NUMBER: str = ""
    SBER_BANK_BIC: str = ""
    SBER_BANK_NAME: str = ""
    SBER_RECIPIENT_NAME: str = ""
    SBER_CORR_ACCOUNT: str = ""

    # --- Billing: VietQR ---------------------------------------------------
    VIETNAM_BANK_CODE: str = ""
    VIETNAM_ACCOUNT_NUMBER: str = ""
    VIETNAM_BANK_NAME: str = ""
    VIETNAM_ACCOUNT_HOLDER: str = ""

    # --- Billing: other providers (stubs) ----------------------------------
    CRYPTOMUS_API_KEY: str = ""
    CRYPTOMUS_MERCHANT_ID: str = ""
    TELEGRAM_STARS_SIGNED_HASH_SECRET: str = ""

    # --- Rate limiting (slowapi; "N/minute" per key) -----------------------
    RATE_LIMIT_DEFAULT: str = "100/minute"  # every endpoint without its own limit, per IP
    RATE_LIMIT_AUTH: str = "10/minute"  # account creation and other sign-in-like actions, per IP
    RATE_LIMIT_PUBLIC: str = "30/minute"  # anonymous endpoints (POST /track/click), per IP
    RATE_LIMIT_HEAVY: str = "5/minute"  # heavy uploads (sales CSV), per user
    RATE_LIMIT_CAMPAIGN_CREATE: str = "5/hour"  # creating a campaign (mass messaging), per user/IP
    # Set to false in tests or behind a proxy that already limits requests.
    RATE_LIMIT_ENABLED: bool = True

    # --- Request size ------------------------------------------------------
    MAX_BODY_BYTES: int = 10 * 1024 * 1024  # 10 MB for ordinary requests
    MAX_UPLOAD_BYTES: int = 50 * 1024 * 1024  # 50 MB for file uploads (screenshots, CSV)

    # --- Referral program --------------------------------------------------
    REFERRAL_REWARD_PERCENT: float = 20.0

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> object:
        """Accept a JSON list (``["*"]``) or a comma-separated string."""
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                return json.loads(raw)
            return [item.strip() for item in raw.split(",") if item.strip()]
        return value

    @field_validator("ADMIN_IDS", mode="before")
    @classmethod
    def _parse_admin_ids(cls, value: object) -> object:
        """Accept a comma-separated string of Telegram ids (``123,456``) or a list."""
        if isinstance(value, str):
            return [int(item.strip()) for item in value.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def _check_production_safety(self) -> Settings:
        """Refuse to start in production with insecure defaults."""
        if self.ENVIRONMENT.lower() == "production":
            if self.SECRET_KEY == _DEFAULT_SECRET_KEY or self.SECRET_KEY == "your_secret_key":
                raise ValueError("SECRET_KEY must be set to a unique value in production")
            if self.AUTH_STUB_ENABLED:
                raise ValueError("AUTH_STUB_ENABLED must be false in production")
        return self

    @property
    def is_production(self) -> bool:
        """True when running with ``ENVIRONMENT=production``."""
        return self.ENVIRONMENT.lower() == "production"

    @property
    def celery_broker_url(self) -> str:
        """Celery broker URL (falls back to ``REDIS_URL``)."""
        return self.CELERY_BROKER_URL or self.REDIS_URL

    @property
    def celery_result_backend(self) -> str:
        """Celery result backend URL (falls back to ``REDIS_URL``)."""
        return self.CELERY_RESULT_BACKEND or self.REDIS_URL


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()


settings: Settings = get_settings()
