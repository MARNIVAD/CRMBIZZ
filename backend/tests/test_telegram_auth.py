"""Telegram Mini App initData validation (the official HMAC scheme) and the auth dependency fallback.

The initData strings are signed here with a test bot token, exactly as Telegram signs them, so the test checks
the real algorithm rather than a copy of it. No database is needed.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest

from app.core.exceptions import InvalidTelegramAuth
from app.core.security import validate_init_data

TEST_BOT_TOKEN = "123456:TEST_TOKEN_ONLY_FOR_TESTS"
MAX_AGE = 3600


def sign(fields: dict[str, str], bot_token: str = TEST_BOT_TOKEN) -> str:
    """Build a query string signed the way Telegram signs initData."""
    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    signature = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode({**fields, "hash": signature})


def _user_json(user_id: int = 622855692) -> str:
    return json.dumps({"id": user_id, "first_name": "Анна", "username": "anna"}, ensure_ascii=False, separators=(",", ":"))


def test_valid_init_data_returns_the_user() -> None:
    init_data = sign({"auth_date": str(int(time.time())), "user": _user_json(622855692), "query_id": "AAH"})
    user = validate_init_data(init_data, TEST_BOT_TOKEN, MAX_AGE)
    assert user.id == 622855692
    assert user.first_name == "Анна"
    assert user.username == "anna"


def test_broken_hash_is_refused() -> None:
    init_data = sign({"auth_date": str(int(time.time())), "user": _user_json()})
    tampered = init_data[:-4] + ("0000" if not init_data.endswith("0000") else "1111")
    with pytest.raises(InvalidTelegramAuth, match="signature mismatch"):
        validate_init_data(tampered, TEST_BOT_TOKEN, MAX_AGE)


def test_data_signed_with_another_token_is_refused() -> None:
    init_data = sign({"auth_date": str(int(time.time())), "user": _user_json()}, bot_token="999:OTHER_BOT")
    with pytest.raises(InvalidTelegramAuth, match="signature mismatch"):
        validate_init_data(init_data, TEST_BOT_TOKEN, MAX_AGE)


def test_old_auth_date_is_refused_even_with_a_valid_signature() -> None:
    two_hours_ago = int(time.time()) - 2 * 3600
    init_data = sign({"auth_date": str(two_hours_ago), "user": _user_json()})
    with pytest.raises(InvalidTelegramAuth, match="expired"):
        validate_init_data(init_data, TEST_BOT_TOKEN, MAX_AGE)


def test_auth_date_just_inside_the_limit_is_accepted() -> None:
    init_data = sign({"auth_date": str(int(time.time()) - 3000), "user": _user_json()})
    assert validate_init_data(init_data, TEST_BOT_TOKEN, MAX_AGE).id == 622855692


def test_missing_hash_is_refused() -> None:
    with pytest.raises(InvalidTelegramAuth, match="no hash"):
        validate_init_data(urlencode({"auth_date": str(int(time.time())), "user": _user_json()}), TEST_BOT_TOKEN, MAX_AGE)


def test_default_max_age_is_one_hour() -> None:
    # The code default, not the value: a local .env may override it (see .env.example).
    from app.core.config import Settings

    assert Settings.model_fields["TELEGRAM_INIT_DATA_MAX_AGE"].default == 3600
