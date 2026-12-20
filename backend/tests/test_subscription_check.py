"""Subscription check on the key actions: an expired paid plan is refused (403), the free tariff is not.

The pure check needs no database. The API tests need PostgreSQL (see conftest.py) and write to TEST_DATABASE_URL only.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select

from app.models.base import utcnow
from app.models.business import Business, Tariff
from app.services.subscription import check_active_subscription
from tests.promo_helpers import API, make_owner, needs_db

EXPIRED_DETAIL = "Подписка истекла. Продлите тариф."


def _business(tariff: Tariff, expires_in_days: int | None) -> SimpleNamespace:
    expires = None if expires_in_days is None else utcnow() + timedelta(days=expires_in_days)
    return SimpleNamespace(tariff=tariff, tariff_expires_at=expires)


@pytest.mark.parametrize(
    ("tariff", "expires_in_days", "active"),
    [
        (Tariff.START, 10, True),  # paid, in force
        (Tariff.BUSINESS, 1, True),
        (Tariff.START, -1, False),  # paid, period ended
        (Tariff.BUSINESS, -30, False),
        (Tariff.FREE, None, True),  # free plan has no expiry and is never blocked
        (Tariff.FREE, -5, True),
    ],
)
def test_check_active_subscription(tariff: Tariff, expires_in_days: int | None, active: bool) -> None:
    assert check_active_subscription(_business(tariff, expires_in_days)) is active  # type: ignore[arg-type]


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()


async def _owner_with_tariff(http: httpx.AsyncClient, tariff: Tariff, expires_in_days: int | None) -> dict[str, str]:
    from app.core.database import async_session_factory

    headers = await make_owner(http)
    owner = int(headers["X-Debug-Telegram-Id"])
    async with async_session_factory() as session:
        business = await session.scalar(select(Business).where(Business.owner_telegram_id == owner))
        assert business is not None
        business.tariff = tariff
        business.tariff_expires_at = None if expires_in_days is None else utcnow() + timedelta(days=expires_in_days)
        await session.commit()
    return headers


@needs_db
async def test_expired_paid_plan_cannot_create_a_client(http: httpx.AsyncClient) -> None:
    headers = await _owner_with_tariff(http, Tariff.START, -1)
    resp = await http.post(f"{API}/clients", json={"first_name": "Анна"}, headers=headers)
    assert resp.status_code == 403
    assert resp.json()["code"] == "subscription_expired"
    assert resp.json()["detail"] == EXPIRED_DETAIL


@needs_db
async def test_expired_paid_plan_cannot_export_csv(http: httpx.AsyncClient) -> None:
    headers = await _owner_with_tariff(http, Tariff.BUSINESS, -2)
    assert (await http.get(f"{API}/clients/export", headers=headers)).status_code == 403
    assert (await http.get(f"{API}/invoices/export", headers=headers)).status_code == 403


@needs_db
async def test_expired_paid_plan_cannot_send_a_campaign(http: httpx.AsyncClient) -> None:
    headers = await _owner_with_tariff(http, Tariff.START, -1)
    campaign_id = str(uuid.uuid4())
    resp = await http.post(f"{API}/campaigns/{campaign_id}/send", headers=headers)
    assert resp.status_code == 403
    assert resp.json()["code"] == "subscription_expired"


@needs_db
async def test_free_tariff_can_still_create_a_client(http: httpx.AsyncClient) -> None:
    headers = await _owner_with_tariff(http, Tariff.FREE, None)
    resp = await http.post(f"{API}/clients", json={"first_name": "Анна"}, headers=headers)
    assert resp.status_code == 201
