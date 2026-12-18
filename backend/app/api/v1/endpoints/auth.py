"""Telegram Mini App authentication (STUB: validates initData, issues no session/JWT yet)."""


from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.limits import limiter
from app.core.security import validate_init_data

router = APIRouter(prefix="/auth", tags=["auth"])


class TelegramAuthRequest(BaseModel):
    """Raw ``Telegram.WebApp.initData`` string."""

    init_data: str = Field(min_length=1)


class TelegramAuthResponse(BaseModel):
    """Validated Telegram identity."""

    telegram_id: int
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None


@router.post("/telegram", response_model=TelegramAuthResponse)
@limiter.limit(lambda: settings.RATE_LIMIT_AUTH)
async def telegram_auth(request: Request, payload: TelegramAuthRequest) -> TelegramAuthResponse:
    """Validate initData and echo the identity. Clients then send initData in ``X-Telegram-Init-Data``."""
    user = validate_init_data(payload.init_data, settings.TELEGRAM_BOT_TOKEN, settings.TELEGRAM_INIT_DATA_MAX_AGE)
    return TelegramAuthResponse(
        telegram_id=user.id, first_name=user.first_name, last_name=user.last_name, username=user.username
    )
