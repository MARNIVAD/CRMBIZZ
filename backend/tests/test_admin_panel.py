"""Platform-admin panel: payouts reduce the reseller's balance everywhere; non-admins get 403. DB tests need PostgreSQL."""

from __future__ import annotations

import random
import uuid
from collections.abc import AsyncIterator
from decimal import Decimal

import httpx
import pytest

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


async def _reseller_with_balance(http: httpx.AsyncClient, commission: str) -> tuple[dict[str, str], int]:
    """A reseller (claimed code) whose referred business has a paid invoice with this commission.

    Returns (reseller headers, reseller telegram id).
    """
    from app.core.database import async_session_factory

    reseller = await make_owner(http)
    code = "R" + "".join(random.choices("23456789ABCDEFGHJKMNPQRSTUVWXYZ", k=5))
    assert (await http.patch(f"{API}/referrals/me", json={"referral_code": code}, headers=reseller)).status_code == 200
    telegram_id = int(reseller["X-Debug-Telegram-Id"])

    referred_headers = {"X-Debug-Telegram-Id": str(random.randint(10**9, 10**10))}
    signup = await http.post(f"{API}/businesses", json={"name": "Referred", "referral_code": code}, headers=referred_headers)
    assert signup.status_code == 201

    async with async_session_factory() as session:
        session.add(
            Invoice(
                id=uuid.uuid4(),
                business_id=uuid.UUID(signup.json()["id"]),
                provider=Provider.BANK_TRANSFER_VIETNAM.value,
                tariff="start",
                period_days=30,
                amount=Decimal("5000.00"),
                currency="USD",
                status=InvoiceStatus.PAID,
                commission_amount=Decimal(commission),
            )
        )
        await session.commit()
    return reseller, telegram_id


@needs_db
async def test_payout_reduces_balance_in_referrals_and_admin_list(http: httpx.AsyncClient) -> None:
    reseller, telegram_id = await _reseller_with_balance(http, "1000.00")

    payout = await http.post(
        f"{API}/admin/resellers/{telegram_id}/payout", json={"amount": 500}, headers=ADMIN_HEADERS
    )
    assert payout.status_code == 200 and payout.json() == {"success": True, "new_balance": 500.0}

    own = (await http.get(f"{API}/referrals/me", headers=reseller)).json()
    assert own["balance"] == 500.0  # the reseller's own screen agrees with the admin panel

    rows = (await http.get(f"{API}/admin/resellers", headers=ADMIN_HEADERS)).json()
    assert [r["balance"] for r in rows if r["telegram_id"] == telegram_id] == [500.0]


@needs_db
async def test_payout_above_balance_is_refused_and_changes_nothing(http: httpx.AsyncClient) -> None:
    reseller, telegram_id = await _reseller_with_balance(http, "1000.00")

    refused = await http.post(
        f"{API}/admin/resellers/{telegram_id}/payout", json={"amount": 1001}, headers=ADMIN_HEADERS
    )
    assert refused.status_code == 422 and refused.json()["code"] == "insufficient_balance"
    assert (await http.get(f"{API}/referrals/me", headers=reseller)).json()["balance"] == 1000.0


@needs_db
async def test_non_admin_gets_403_on_every_admin_endpoint(http: httpx.AsyncClient) -> None:
    owner = await make_owner(http)
    assert (await http.get(f"{API}/admin/overview", headers=owner)).status_code == 403
    assert (await http.get(f"{API}/admin/resellers", headers=owner)).status_code == 403
    assert (
        await http.post(f"{API}/admin/resellers/1/payout", json={"amount": 1}, headers=owner)
    ).status_code == 403
