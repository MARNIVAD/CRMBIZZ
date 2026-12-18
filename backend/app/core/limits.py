"""Rate limiting (slowapi) and request-size limits.

Keys: per IP by default. The dev header (AUTH_STUB_ENABLED only) gives a per-user bucket. Real initData
is not a key because it is unverified at this point.
"""

from __future__ import annotations

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import settings


def _client_key(request: Request) -> str:
    """Per-user bucket for the dev header only; otherwise per IP.

    initData is NOT used as a key: it is not verified before the limiter runs, so a caller could mint a new
    key with every request and bypass the limit. The IP cannot be chosen by the caller in the same way.
    """
    debug_id = request.headers.get("x-debug-telegram-id")
    if debug_id and settings.AUTH_STUB_ENABLED:
        return f"user:{debug_id}"
    return f"ip:{get_remote_address(request)}"


limiter = Limiter(
    key_func=_client_key,
    default_limits=[settings.RATE_LIMIT_DEFAULT],
    enabled=settings.RATE_LIMIT_ENABLED,
    headers_enabled=False,
)


def retry_after_message(seconds: int) -> str:
    """Human message shown when a limit is exceeded (Russian, as the app's UI is)."""
    return f"Слишком много запросов. Попробуйте через {seconds} секунд."
