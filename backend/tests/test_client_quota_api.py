"""POST /clients is refused with 403 once the active clients fill the tariff quota.

The owner is on the FREE tariff (limit from TARIFF_CLIENT_LIMITS). The quota is filled with active clients
written straight to the DB; an archived client must not block the next creation. PostgreSQL only (see conftest.py).
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app.models.base import utcnow
from app.models.business import Business, Tariff
from app.models.client import Client
from app.services.subscription import get_client_limit
from tests.promo_helpers import API, make_owner, needs_db


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()


def _client(business_id: uuid.UUID, index: int, *, archived: bool, bounce_count: int = 0) -> Client:
    now = utcnow()
    return Client(
        business_id=business_id,
        first_name=f"Seed {index}",
        qr_token=uuid.uuid4().hex,
        promo_code=uuid.uuid4().hex[:12].upper(),
        created_at=now - timedelta(days=5),
        last_activity_at=now - timedelta(days=5),
        is_archived=archived,
        bounce_count=bounce_count,
    )


async def _fill_quota(headers: dict[str, str], *, active: int, archived: int = 0, bounced: int = 0) -> None:
    """Seed the owner's business: `active` clients that count toward the quota, plus clients that must not count.

    `archived` clients are archived; `bounced` clients have bounce_count = 3 (the threshold), so they are not active.
    """
    from app.core.database import async_session_factory

    owner = int(headers["X-Debug-Telegram-Id"])
    async with async_session_factory() as session:
        business = await session.scalar(select(Business).where(Business.owner_telegram_id == owner))
        assert business is not None
        index = 0
        for _ in range(active):
            session.add(_client(business.id, index, archived=False))
            index += 1
        for _ in range(archived):
            session.add(_client(business.id, index, archived=True))
            index += 1
        for _ in range(bounced):
            session.add(_client(business.id, index, archived=False, bounce_count=3))
            index += 1
        await session.commit()


@needs_db
async def test_creating_a_client_over_the_active_quota_is_refused(http: httpx.AsyncClient) -> None:
    headers = await make_owner(http)
    await _fill_quota(headers, active=get_client_limit(Tariff.FREE))

    resp = await http.post(f"{API}/clients", json={"first_name": "Over"}, headers=headers)

    assert resp.status_code == 403
    assert resp.json()["code"] == "business_limit_exceeded"


@needs_db
async def test_archived_clients_do_not_block_a_new_one(http: httpx.AsyncClient) -> None:
    headers = await make_owner(http)
    # One free slot left: the archived and bounced clients must not take it (counting them would refuse the client).
    await _fill_quota(headers, active=get_client_limit(Tariff.FREE) - 1, archived=5, bounced=5)

    resp = await http.post(f"{API}/clients", json={"first_name": "Fits"}, headers=headers)

    assert resp.status_code == 201
