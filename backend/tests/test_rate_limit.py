"""Rate limiting: 429 with Retry-After and a Russian message, and limits that are per IP.

The limiter is switched on for these tests only (conftest.py turns it off for the rest of the suite, because
the suite sends many requests from one client). Requests use the auth endpoint, whose limit is 10 per minute.
No database is needed: the limit is checked before the endpoint body runs.
"""

from __future__ import annotations

from collections.abc import Iterator

import httpx
import pytest

from app.core.config import settings
from app.core.limits import limiter
from tests.promo_helpers import make_owner, needs_db

AUTH_PATH = "/api/v1/auth/telegram"
BAD_PAYLOAD = {"init_data": "x=1"}  # fails validation (401), but it is counted by the limiter
AUTH_LIMIT = 10  # settings.RATE_LIMIT_AUTH defaults to 10/minute


@pytest.fixture
def rate_limit_on(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Switch the limiter on for one test and start each test with empty counters."""
    from app.core import limits

    monkeypatch.setattr(limits.limiter, "enabled", True)
    limiter.reset()
    yield
    limiter.reset()


def _client(ip: str) -> httpx.AsyncClient:
    from app.main import app

    transport = httpx.ASGITransport(app=app, client=(ip, 80))
    return httpx.AsyncClient(transport=transport, base_url="http://t")


async def test_auth_limit_is_10_per_minute_by_default() -> None:
    assert settings.RATE_LIMIT_AUTH == "10/minute"


async def test_eleventh_request_is_429_with_retry_after_and_russian_message(rate_limit_on: None) -> None:
    async with _client("10.10.10.10") as http:
        statuses = [(await http.post(AUTH_PATH, json=BAD_PAYLOAD)).status_code for _ in range(AUTH_LIMIT + 1)]
        last = await http.post(AUTH_PATH, json=BAD_PAYLOAD)

    # The first 10 reach the endpoint: a validation error (401), not a rate-limit error.
    assert statuses[:AUTH_LIMIT] == [401] * AUTH_LIMIT
    assert statuses[AUTH_LIMIT] == 429

    assert last.status_code == 429
    assert last.headers.get("retry-after") == "60"
    body = last.json()
    assert body["success"] is False
    assert body["code"] == "rate_limited"
    assert body["detail"].startswith("Слишком много запросов")


CAMPAIGN_PATH = "/api/v1/campaigns"


async def test_campaign_create_limit_is_5_per_hour_by_default() -> None:
    assert settings.RATE_LIMIT_CAMPAIGN_CREATE == "5/hour"


CAMPAIGN_PAYLOAD = {"name": "Promo", "message_text": "Hello"}


@needs_db
async def test_campaign_create_is_limited_to_five_per_hour(rate_limit_on: None) -> None:
    """Mass messaging: the sixth campaign within the hour is refused with 429 and Retry-After = 3600.

    The endpoint needs an authenticated business owner, and authentication runs before the rate-limit decorator: an
    anonymous request is answered 401 and does not count. So the test uses a real owner (``make_owner``, the same
    dev-header helper the other campaign tests use). The limit is per user, so this owner's budget is its own.
    """
    limit = 5
    async with _client("20.20.20.20") as http:
        headers = await make_owner(http)
        statuses = [
            (await http.post(CAMPAIGN_PATH, json=CAMPAIGN_PAYLOAD, headers=headers)).status_code for _ in range(limit)
        ]
        last = await http.post(CAMPAIGN_PATH, json=CAMPAIGN_PAYLOAD, headers=headers)

    assert statuses == [201] * limit
    assert last.status_code == 429
    assert last.headers.get("retry-after") == "3600"
    assert last.json()["code"] == "rate_limited"


async def test_limit_is_per_ip_not_global(rate_limit_on: None) -> None:
    async with _client("1.1.1.1") as client_a, _client("2.2.2.2") as client_b:
        for _ in range(AUTH_LIMIT):
            assert (await client_a.post(AUTH_PATH, json=BAD_PAYLOAD)).status_code == 401

        # client_a has used its whole budget ...
        assert (await client_a.post(AUTH_PATH, json=BAD_PAYLOAD)).status_code == 429
        # ... but client_b, a different IP, still has its own budget.
        assert (await client_b.post(AUTH_PATH, json=BAD_PAYLOAD)).status_code == 401
        # client_a stays limited.
        assert (await client_a.post(AUTH_PATH, json=BAD_PAYLOAD)).status_code == 429
