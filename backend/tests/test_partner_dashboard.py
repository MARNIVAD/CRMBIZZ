"""Partner dashboard and admin partner management: stats, transactions, the leader flag, and admin-only access.

PostgreSQL only (see conftest.py); writes go to TEST_DATABASE_URL only.
"""

from __future__ import annotations

import random
import uuid
from collections.abc import AsyncIterator
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select

from tests.promo_helpers import API, make_owner, needs_db

ADMIN_HEADERS = {"X-Debug-Telegram-Id": "999"}  # TELEGRAM_ADMIN_ID in conftest.py


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()


async def _partner(http: httpx.AsyncClient) -> tuple[dict[str, str], str]:
    headers = await make_owner(http)
    code = "D" + "".join(random.choices("23456789ABCDEFGHJKMNPQRSTUVWXYZ", k=5))
    assert (await http.patch(f"{API}/referrals/me", json={"referral_code": code}, headers=headers)).status_code == 200
    return headers, code


async def _business_of(headers: dict[str, str]):  # type: ignore[no-untyped-def]
    from app.core.database import async_session_factory
    from app.models.business import Business

    owner = int(headers["X-Debug-Telegram-Id"])
    async with async_session_factory() as session:
        return await session.scalar(select(Business).where(Business.owner_telegram_id == owner))


@needs_db
async def test_partner_stats_reports_the_rate_and_zero_for_a_new_partner(http: httpx.AsyncClient) -> None:
    headers, _ = await _partner(http)

    body = (await http.get(f"{API}/partner/stats", headers=headers)).json()

    assert body == {"total_earned": 0.0, "pending_payout": 0.0, "total_referred_clients": 0, "my_rate": 20.0}


@needs_db
async def test_leader_is_shown_the_30_percent_rate(http: httpx.AsyncClient) -> None:
    headers, _ = await _partner(http)
    from app.core.database import async_session_factory

    business = await _business_of(headers)
    assert business is not None
    async with async_session_factory() as session:
        stored = await session.get(type(business), business.id)
        assert stored is not None
        stored.is_leader = True
        await session.commit()

    body = (await http.get(f"{API}/partner/stats", headers=headers)).json()
    assert body["my_rate"] == 30.0


@needs_db
async def test_admin_can_switch_the_leader_flag_and_others_cannot(http: httpx.AsyncClient) -> None:
    headers, _ = await _partner(http)
    business = await _business_of(headers)
    assert business is not None

    forbidden = await http.patch(
        f"{API}/admin/partners/{business.id}/leader", json={"is_leader": True}, headers=headers
    )
    assert forbidden.status_code == 403

    ok = await http.patch(
        f"{API}/admin/partners/{business.id}/leader", json={"is_leader": True}, headers=ADMIN_HEADERS
    )
    assert ok.status_code == 200
    assert ok.json()["is_leader"] is True
    assert ok.json()["rate"] == 30.0


@needs_db
async def test_partner_transactions_list_the_commissions_of_referred_payments(http: httpx.AsyncClient) -> None:
    from app.core.database import async_session_factory
    from app.models.invoice import Invoice, InvoiceStatus, Provider

    partner_headers, code = await _partner(http)
    client_headers = await make_owner(http)
    applied = await http.post(f"{API}/promo/validate", json={"promo_code": code}, headers=client_headers)
    assert applied.status_code == 200

    client_business = await _business_of(client_headers)
    assert client_business is not None
    async with async_session_factory() as session:
        session.add(
            Invoice(
                business_id=client_business.id,
                provider=Provider.BANK_TRANSFER_VIETNAM.value,
                tariff="start",
                period_days=30,
                amount=Decimal("1000.00"),
                currency="USD",
                status=InvoiceStatus.PAID,
                commission_amount=Decimal("180.00"),
            )
        )
        await session.commit()

    body = (await http.get(f"{API}/partner/transactions", headers=partner_headers)).json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["commission_amount"] == 180.0
    assert item["sale_amount"] == 1000.0
    assert item["client_business_id"] == str(client_business.id)


@needs_db
async def test_admin_partner_list_contains_the_partner(http: httpx.AsyncClient) -> None:
    _, code = await _partner(http)

    rows = (await http.get(f"{API}/admin/partners", headers=ADMIN_HEADERS)).json()

    mine = [row for row in rows if row["promo_code"] == code]
    assert len(mine) == 1
    assert mine[0]["rate"] == 20.0
    assert mine[0]["is_leader"] is False
    assert uuid.UUID(mine[0]["business_id"])


@needs_db
async def test_partner_endpoints_refuse_anonymous_callers(http: httpx.AsyncClient) -> None:
    assert (await http.get(f"{API}/partner/stats")).status_code == 401
    assert (await http.get(f"{API}/partner/transactions")).status_code == 401
    assert (await http.get(f"{API}/admin/partners")).status_code == 401
