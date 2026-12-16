"""Telegram Mini App authentication helpers.

``validate_init_data`` implements the official algorithm
(https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app).
Session/JWT issuing is intentionally NOT implemented yet (stub scope).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl

from app.core.exceptions import InvalidTelegramAuth


@dataclass(frozen=True, slots=True)
class TelegramUser:
    """Minimal Telegram user extracted from initData."""

    id: int
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None
    language_code: str | None = None


def validate_init_data(init_data: str, bot_token: str, max_age: int = 86400) -> TelegramUser:
    """Verify Telegram ``initData`` signature and freshness, return the user.

    Raises:
        InvalidTelegramAuth: if the data is malformed, expired or the hash mismatches.
    """
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
    except ValueError as exc:
        raise InvalidTelegramAuth("Malformed initData") from exc

    received_hash = pairs.pop("hash", None)
    if not received_hash:
        raise InvalidTelegramAuth("initData has no hash")

    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hash, received_hash):
        raise InvalidTelegramAuth("initData signature mismatch")

    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except ValueError as exc:
        raise InvalidTelegramAuth("Invalid auth_date") from exc
    if auth_date <= 0 or time.time() - auth_date > max_age:
        raise InvalidTelegramAuth("initData expired")

    try:
        user = json.loads(pairs["user"])
        user_id = int(user["id"])
    except (KeyError, ValueError, TypeError) as exc:
        raise InvalidTelegramAuth("initData has no valid user") from exc

    return TelegramUser(
        id=user_id,
        first_name=user.get("first_name"),
        last_name=user.get("last_name"),
        username=user.get("username"),
        language_code=user.get("language_code"),
    )
