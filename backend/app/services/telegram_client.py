"""Minimal Telegram Bot API client: ``sendMessage`` with an outcome the campaign code can act on."""

from __future__ import annotations

import enum
import logging
from dataclasses import dataclass

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class SendOutcome(str, enum.Enum):
    """What happened to one message (maps onto ``MessageStatus``)."""

    SENT = "sent"  # accepted by Telegram
    BLOCKED = "blocked"  # the user blocked the bot / deactivated / never started it (403)
    FAILED = "failed"  # anything else: bad chat, timeout, network, rate limit, server error


@dataclass(frozen=True, slots=True)
class SendResult:
    outcome: SendOutcome
    message_id: int | None = None
    error: str | None = None  # short, token-free description for logs


def _describe(response: httpx.Response) -> str:
    """Telegram's own ``description`` (never contains the token) or the HTTP status."""
    try:
        return str(response.json().get("description") or f"HTTP {response.status_code}")
    except ValueError:
        return f"HTTP {response.status_code}"


async def send_message(client: httpx.AsyncClient, chat_id: int, text: str) -> SendResult:
    """Send ``text`` to ``chat_id``. Never raises: every failure becomes a :class:`SendResult`.

    The error text is deliberately built from Telegram's description / the exception class only,
    because ``str(httpx_error)`` can contain the request URL, and the URL contains the bot token.
    """
    url = f"{settings.TELEGRAM_API_BASE_URL}/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        response = await client.post(url, json={"chat_id": chat_id, "text": text}, timeout=settings.TELEGRAM_SEND_TIMEOUT)
    except httpx.TimeoutException:
        return SendResult(SendOutcome.FAILED, error="timeout")
    except httpx.HTTPError as exc:
        return SendResult(SendOutcome.FAILED, error=f"network error ({type(exc).__name__})")

    if response.status_code == 200:
        try:
            return SendResult(SendOutcome.SENT, message_id=int(response.json()["result"]["message_id"]))
        except (ValueError, KeyError, TypeError):
            return SendResult(SendOutcome.FAILED, error="unexpected response from Telegram")
    if response.status_code == 403:
        return SendResult(SendOutcome.BLOCKED, error=_describe(response))
    if response.status_code == 429:
        return SendResult(SendOutcome.FAILED, error="rate limited by Telegram (429)")
    return SendResult(SendOutcome.FAILED, error=_describe(response))
