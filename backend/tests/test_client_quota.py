"""Client quota: only active clients count toward the tariff limit.

A client is active when (created recently OR interacted within 90 days) AND not archived AND bounce_count < 3.
The DB tests need PostgreSQL (see conftest.py) and write to TEST_DATABASE_URL only.
"""

from __future__ import annotations

import random
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models.business import Business, Tariff
from app.models.client import Client
from app.services.client_service import TARIFF_CLIENT_LIMITS
from app.services.subscription import (
    check_client_quota,
    count_active_clients,
    get_client_limit,
)
from tests.promo_helpers import needs_db

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
RECENT = NOW - timedelta(days=10)  # inside the 90-day window
OLD = NOW - timedelta(days=200)  # outside the window


def test_get_client_limit_matches_the_stored_tariff_limits() -> None:
    assert get_client_limit(Tariff.FREE) == TARIFF_CLIENT_LIMITS[Tariff.FREE]
    assert get_client_limit(Tariff.START) == TARIFF_CLIENT_LIMITS[Tariff.START]
    assert get_client_limit(Tariff.BUSINESS) == TARIFF_CLIENT_LIMITS[Tariff.BUSINESS]


async def _business_with_clients(db, clients: list[dict]) -> Business:  # type: ignore[no-untyped-def]
    """A business plus one client per spec (created_at, last_activity_at, optional is_archived / bounce_count)."""
    business = Business(owner_telegram_id=random.randint(9 * 10**9, 10**10), name="Quota", tariff=Tariff.FREE)
    db.add(business)
    await db.flush()
    for index, spec in enumerate(clients):
        db.add(
            Client(
                business_id=business.id,
                first_name=f"c{index}",
                qr_token=uuid.uuid4().hex,
                promo_code=uuid.uuid4().hex[:12].upper(),
                created_at=spec["created_at"],
                last_activity_at=spec["last_activity_at"],
                is_archived=spec.get("is_archived", False),
                bounce_count=spec.get("bounce_count", 0),
            )
        )
    await db.flush()
    return business



@needs_db
async def test_count_active_clients_applies_every_rule() -> None:
    from app.core.database import async_session_factory

    async with async_session_factory() as db:
        business = await _business_with_clients(
            db,
            [
                {"created_at": RECENT, "last_activity_at": RECENT},  # active
                {"created_at": OLD, "last_activity_at": RECENT},  # active: old but touched recently
                {"created_at": OLD, "last_activity_at": OLD},  # inactive: nothing in 90 days
                {"created_at": RECENT, "last_activity_at": RECENT, "is_archived": True},  # archived
                {"created_at": RECENT, "last_activity_at": RECENT, "bounce_count": 2},  # still active
                {"created_at": RECENT, "last_activity_at": RECENT, "bounce_count": 3},  # too many bounces
            ],
        )
        await db.commit()
        business_id = business.id

    async with async_session_factory() as db:
        assert await count_active_clients(db, business_id, NOW) == 3


@needs_db
async def test_quota_blocks_when_active_clients_reach_the_limit() -> None:
    """Archived clients do not take a slot: the quota is full only with `limit` active clients."""
    from app.core.database import async_session_factory

    limit = get_client_limit(Tariff.FREE)
    clients = [{"created_at": RECENT, "last_activity_at": RECENT} for _ in range(limit)]
    clients.append({"created_at": RECENT, "last_activity_at": RECENT, "is_archived": True})

    async with async_session_factory() as db:
        business = await _business_with_clients(db, clients)
        await db.commit()
        business_id = business.id

    async with async_session_factory() as db:
        business = await db.get(Business, business_id)
        assert business is not None
        assert await count_active_clients(db, business_id, NOW) == limit
        assert await check_client_quota(business, db, NOW) is False


@needs_db
async def test_quota_allows_one_more_when_below_the_limit() -> None:
    from app.core.database import async_session_factory

    limit = get_client_limit(Tariff.FREE)
    clients = [{"created_at": RECENT, "last_activity_at": RECENT} for _ in range(limit - 1)]
    clients += [{"created_at": RECENT, "last_activity_at": RECENT, "is_archived": True} for _ in range(5)]

    async with async_session_factory() as db:
        business = await _business_with_clients(db, clients)
        await db.commit()
        business_id = business.id

    async with async_session_factory() as db:
        business = await db.get(Business, business_id)
        assert business is not None
        assert await check_client_quota(business, db, NOW) is True


@needs_db
async def test_archiving_a_client_frees_a_slot() -> None:
    from app.core.database import async_session_factory

    limit = get_client_limit(Tariff.FREE)
    async with async_session_factory() as db:
        business = await _business_with_clients(
            db, [{"created_at": RECENT, "last_activity_at": RECENT} for _ in range(limit)]
        )
        await db.commit()
        business_id = business.id

    async with async_session_factory() as db:
        business = await db.get(Business, business_id)
        assert business is not None
        assert await check_client_quota(business, db, NOW) is False
        victim = await db.scalar(select(Client).where(Client.business_id == business_id).limit(1))
        assert victim is not None
        victim.is_archived = True
        await db.commit()

    async with async_session_factory() as db:
        business = await db.get(Business, business_id)
        assert business is not None
        assert await check_client_quota(business, db, NOW) is True
