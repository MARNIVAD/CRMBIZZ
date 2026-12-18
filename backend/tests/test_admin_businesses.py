"""GET /admin/businesses: subscription status, months, last payment, total paid, reseller flag. DB tests need PostgreSQL."""

from __future__ import annotations

import random
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select

from app.models.base import utcnow
from app.models.business import Business, Tariff
from app.models.invoice import Invoice, InvoiceStatus, Provider
from tests.promo_helpers import API, make_owner, needs_db

ADMIN_HEADERS = {"X-Debug-Telegram-Id": "999"}  # TELEGRAM_ADMIN_ID in conftest.py


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()  # pooled connections belong to this test's event loop


async def _business(http: httpx.AsyncClient, *, tariff: Tariff, expires_in_days: int | None, code: bool = False) -> uuid.UUID:
    """A business with the given tariff state; ``code`` makes it a reseller."""
    from app.core.database import async_session_factory

    headers = await make_owner(http)
    owner = int(headers["X-Debug-Telegram-Id"])
    async with async_session_factory() as session:
        business = await session.scalar(select(Business).where(Business.owner_telegram_id == owner))
        assert business is not None
        business.tariff = tariff
        business.tariff_expires_at = None if expires_in_days is None else utcnow() + timedelta(days=expires_in_days)
        if code:
            business.referral_code = "R" + "".join(random.choices("23456789ABCDEFGHJKMNPQRSTUVWXYZ", k=5))
        await session.commit()
        return business.id


async def _paid(business_id: uuid.UUID, amount: str, period_days: int, paid_days_ago: int) -> None:
    from app.core.database import async_session_factory

    async with async_session_factory() as session:
        session.add(
            Invoice(
                id=uuid.uuid4(),
                business_id=business_id,
                provider=Provider.BANK_TRANSFER_VIETNAM.value,
                tariff="start",
                period_days=period_days,
                amount=Decimal(amount),
                currency="USD",
                status=InvoiceStatus.PAID,
                paid_at=utcnow() - timedelta(days=paid_days_ago),
            )
        )
        await session.commit()


async def _list(http: httpx.AsyncClient, query: str = "") -> list[dict]:
    response = await http.get(f"{API}/admin/businesses{query}", headers=ADMIN_HEADERS)
    assert response.status_code == 200, response.text
    return response.json()


@needs_db
async def test_fields_and_totals_of_a_paying_reseller(http: httpx.AsyncClient) -> None:
    business_id = await _business(http, tariff=Tariff.START, expires_in_days=20, code=True)
    await _paid(business_id, "100.00", period_days=30, paid_days_ago=10)
    await _paid(business_id, "250.50", period_days=60, paid_days_ago=2)

    row = next(r for r in await _list(http) if r["id"] == str(business_id))
    assert row["subscription_status"] == "active"
    assert row["subscription_months"] == 3  # (30 + 60) days // 30
    assert row["total_paid"] == 350.5
    assert row["is_reseller"] is True
    assert row["last_payment_date"] is not None
    assert set(row) == {
        "id", "telegram_id", "name", "created_at", "subscription_status",
        "subscription_months", "last_payment_date", "total_paid", "is_reseller",
    }


@needs_db
async def test_paid_tariff_past_expiry_is_expired(http: httpx.AsyncClient) -> None:
    business_id = await _business(http, tariff=Tariff.START, expires_in_days=-3)
    await _paid(business_id, "100.00", period_days=30, paid_days_ago=40)

    row = next(r for r in await _list(http) if r["id"] == str(business_id))
    assert row["subscription_status"] == "expired"
    assert row["is_reseller"] is False


@needs_db
async def test_business_without_payments_is_none_even_with_a_tariff(http: httpx.AsyncClient) -> None:
    business_id = await _business(http, tariff=Tariff.START, expires_in_days=30)

    row = next(r for r in await _list(http) if r["id"] == str(business_id))
    assert row["subscription_status"] == "none"
    assert row["subscription_months"] == 0 and row["total_paid"] == 0.0 and row["last_payment_date"] is None


@needs_db
async def test_filter_and_ordering(http: httpx.AsyncClient) -> None:
    active = await _business(http, tariff=Tariff.START, expires_in_days=10)
    await _paid(active, "100.00", period_days=30, paid_days_ago=5)
    expired = await _business(http, tariff=Tariff.START, expires_in_days=-1)
    await _paid(expired, "100.00", period_days=30, paid_days_ago=60)

    only_active = await _list(http, "?status=active")
    assert {r["subscription_status"] for r in only_active} == {"active"}
    assert str(active) in {r["id"] for r in only_active}

    only_expired = await _list(http, "?status=expired")
    assert str(expired) in {r["id"] for r in only_expired}
    assert str(active) not in {r["id"] for r in only_expired}

    # Active rows come before expired rows in the full list.
    statuses = [r["subscription_status"] for r in await _list(http)]
    order = {"active": 0, "expired": 1, "none": 2}
    assert statuses == sorted(statuses, key=order.__getitem__)


@needs_db
async def test_unknown_status_is_rejected(http: httpx.AsyncClient) -> None:
    assert (await http.get(f"{API}/admin/businesses?status=bogus", headers=ADMIN_HEADERS)).status_code == 422


@needs_db
async def test_non_admin_gets_403(http: httpx.AsyncClient) -> None:
    owner = await make_owner(http)
    assert (await http.get(f"{API}/admin/businesses", headers=owner)).status_code == 403
