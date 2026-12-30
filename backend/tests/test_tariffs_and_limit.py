"""Tariff grid, the partner discount on top of a step, and the client-base limit (live clients only, no deletion).

The pure rules run without a database. The limit and the sleeping clients run against PostgreSQL (see conftest.py).
"""

from __future__ import annotations

import random
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest

from app.core.tariff_grid import (
    BLOCK_SHARE,
    DEFAULT_CLIENT_LIMIT,
    PARTNER_DISCOUNT_MONTHS,
    TARIFF_GRID,
    WARNING_SHARE,
    discounted_price,
    step_for_clients,
    step_for_limit,
)
from app.services.client_limit import state_for
from tests.promo_helpers import API, make_owner, needs_db

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
RECENT = NOW - timedelta(days=10)  # inside the 90-day window
OLD = NOW - timedelta(days=200)  # sleeping: nothing for 90+ days

# --- the grid (pure) ----------------------------------------------------------------------------------------------


def test_grid_matches_the_agreed_prices() -> None:
    assert [(step.limit, step.monthly_price) for step in TARIFF_GRID] == [
        (200, Decimal("990")),
        (500, Decimal("1490")),
        (1000, Decimal("1990")),
        (2500, Decimal("2990")),
        (5000, Decimal("4490")),
    ]


def test_default_limit_is_the_first_step() -> None:
    assert DEFAULT_CLIENT_LIMIT == 200
    assert step_for_limit(DEFAULT_CLIENT_LIMIT).monthly_price == Decimal("990")


def test_partner_discount_is_ten_percent_for_three_months_on_top_of_the_step() -> None:
    assert PARTNER_DISCOUNT_MONTHS == 3
    # 990 -> 891.00, 1490 -> 1341.00, 4490 -> 4041.00: the discount is taken from the chosen step's price.
    assert discounted_price(Decimal("990"), partner_discount=True) == Decimal("891.00")
    assert discounted_price(Decimal("1490"), partner_discount=True) == Decimal("1341.00")
    assert discounted_price(Decimal("4490"), partner_discount=True) == Decimal("4041.00")


def test_without_partner_code_the_price_is_unchanged() -> None:
    assert discounted_price(Decimal("1990"), partner_discount=False) == Decimal("1990")


def test_discount_rounds_to_kopecks() -> None:
    # 1 RUB with 10% off is 0.90 exactly; 0.15 -> 0.135 must round half-up to 0.14 (kopecks).
    assert discounted_price(Decimal("0.15"), partner_discount=True) == Decimal("0.14")


def test_step_is_chosen_by_live_clients() -> None:
    assert step_for_clients(0).limit == 200  # type: ignore[union-attr]
    assert step_for_clients(200).limit == 200  # type: ignore[union-attr]
    assert step_for_clients(201).limit == 500  # type: ignore[union-attr]
    assert step_for_clients(5000).limit == 5000  # type: ignore[union-attr]
    assert step_for_clients(5001) is None  # above the last priced step: on request


# --- the limit thresholds (pure) ------------------------------------------------------------------------------------


def test_warning_starts_at_eighty_percent_and_block_at_one_hundred() -> None:
    assert WARNING_SHARE == Decimal("0.8") and BLOCK_SHARE == Decimal("1")
    limit = 200
    assert state_for(active=159, sleeping=0, limit=limit).limit_warning is False  # 79.5%
    assert state_for(active=160, sleeping=0, limit=limit).limit_warning is True  # exactly 80%
    assert state_for(active=199, sleeping=0, limit=limit).limit_reached is False  # 99.5%
    assert state_for(active=200, sleeping=0, limit=limit).limit_reached is True  # exactly 100%


def test_above_the_limit_is_still_reached_and_warned() -> None:
    state = state_for(active=250, sleeping=0, limit=200)
    assert state.limit_warning is True and state.limit_reached is True


def test_sleeping_clients_are_reported_separately_and_do_not_count() -> None:
    state = state_for(active=10, sleeping=500, limit=200)
    assert state.active == 10 and state.sleeping == 500
    assert state.limit_warning is False and state.limit_reached is False


# --- database: live clients only, nothing is deleted ---------------------------------------------------------------


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()


async def _business_with_clients(clients: list[dict]):  # type: ignore[no-untyped-def]
    """A business plus one client per spec (created_at, last_activity_at, optional is_archived, bounce_count)."""
    from app.core.database import async_session_factory
    from app.models.business import Business
    from app.models.client import Client

    async with async_session_factory() as db:
        business = Business(owner_telegram_id=random.randint(9 * 10**9, 10**10), name="Limit")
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
        await db.commit()
        return business.id


@needs_db
async def test_sleeping_clients_are_neither_deleted_nor_counted() -> None:
    from sqlalchemy import func, select

    from app.core.database import async_session_factory
    from app.models.client import Client
    from app.services.client_limit import client_limit_state

    business_id = await _business_with_clients(
        [{"created_at": RECENT, "last_activity_at": RECENT}] * 2
        + [{"created_at": OLD, "last_activity_at": OLD}] * 3  # sleeping: 90+ days of silence
    )

    async with async_session_factory() as db:
        state = await client_limit_state(db, business_id, now=NOW)
        total = await db.scalar(select(func.count(Client.id)).where(Client.business_id == business_id))
    assert state.active == 2 and state.sleeping == 3  # the sleeping ones are shown, not counted
    assert total == 5  # and nothing was removed


@needs_db
async def test_blocked_bot_clients_do_not_count() -> None:
    from app.core.database import async_session_factory
    from app.services.client_limit import client_limit_state

    business_id = await _business_with_clients(
        [{"created_at": RECENT, "last_activity_at": RECENT}] * 3
        + [{"created_at": RECENT, "last_activity_at": RECENT, "bounce_count": 3}] * 2  # blocked the bot
    )
    async with async_session_factory() as db:
        state = await client_limit_state(db, business_id, now=NOW)
    assert state.active == 3


@needs_db
async def test_qr_registration_saves_the_client_even_at_the_limit(http: httpx.AsyncClient) -> None:
    """At 100% a new client who scans the QR code is still saved (only mailings and codes are blocked)."""
    from sqlalchemy import func, select

    from app.core.database import async_session_factory
    from app.models.business import Business
    from app.models.client import Client
    from app.services.client_service import register_telegram_client

    owner = await make_owner(http)
    async with async_session_factory() as db:
        business = await db.scalar(select(Business).where(Business.owner_telegram_id == int(owner["X-Debug-Telegram-Id"])))
        assert business is not None
        business_id = business.id
        # Fill the base to the limit with live clients.
        for index in range(DEFAULT_CLIENT_LIMIT):
            db.add(
                Client(
                    business_id=business_id,
                    first_name=f"f{index}",
                    qr_token=uuid.uuid4().hex,
                    promo_code=uuid.uuid4().hex[:12].upper(),
                    last_activity_at=RECENT,
                )
            )
        await db.commit()

    async with async_session_factory() as db:
        business = await db.get(Business, business_id)
        assert business is not None
        client, is_new = await register_telegram_client(
            db, business, telegram_id=random.randint(10**9, 10**10), first_name="Новая", last_name=None
        )
        await db.commit()
        new_id = client.id
        is_new_flag = is_new

    async with async_session_factory() as db:
        saved = await db.get(Client, new_id)
    assert is_new_flag is True and saved is not None  # saved, not refused


@needs_db
async def test_mass_mailing_is_refused_at_the_limit_and_points_to_tariffs(http: httpx.AsyncClient) -> None:
    """At 100% the send is refused with client_limit_reached (409) and the campaign is not started."""
    from sqlalchemy import select

    from app.core.database import async_session_factory
    from app.models.business import Business
    from app.models.client import Client

    owner = await make_owner(http)
    async with async_session_factory() as db:
        business = await db.scalar(select(Business).where(Business.owner_telegram_id == int(owner["X-Debug-Telegram-Id"])))
        assert business is not None
        for index in range(DEFAULT_CLIENT_LIMIT):
            db.add(
                Client(
                    business_id=business.id,
                    first_name=f"m{index}",
                    qr_token=uuid.uuid4().hex,
                    promo_code=uuid.uuid4().hex[:12].upper(),
                    last_activity_at=RECENT,
                )
            )
        await db.commit()

    created = await http.post(f"{API}/campaigns", json={"name": "Limit", "message_text": "x"}, headers=owner)
    assert created.status_code == 201, created.text
    campaign_id = created.json()["id"]

    resp = await http.post(f"{API}/campaigns/{campaign_id}/send", headers=owner)
    assert resp.status_code == 409
    assert resp.json()["code"] == "client_limit_reached"

    # The campaign did not leave the draft state.
    fetched = await http.get(f"{API}/campaigns/{campaign_id}", headers=owner)
    assert fetched.json()["status"] == "draft"


@needs_db
async def test_limits_me_reports_warning_and_block_flags(http: httpx.AsyncClient) -> None:
    """GET /limits/me: 80% sets limit_warning, 100% sets limit_reached, sleeping clients are reported but not counted."""
    from sqlalchemy import select

    from app.core.database import async_session_factory
    from app.models.business import Business
    from app.models.client import Client

    owner = await make_owner(http)
    async with async_session_factory() as db:
        business = await db.scalar(select(Business).where(Business.owner_telegram_id == int(owner["X-Debug-Telegram-Id"])))
        assert business is not None
        for index in range(160):  # 80% of 200
            db.add(
                Client(
                    business_id=business.id,
                    first_name=f"w{index}",
                    qr_token=uuid.uuid4().hex,
                    promo_code=uuid.uuid4().hex[:12].upper(),
                    last_activity_at=RECENT,
                )
            )
        for index in range(4):  # sleeping: must be shown, not counted
            db.add(
                Client(
                    business_id=business.id,
                    first_name=f"s{index}",
                    qr_token=uuid.uuid4().hex,
                    promo_code=uuid.uuid4().hex[:12].upper(),
                    created_at=OLD,
                    last_activity_at=OLD,
                )
            )
        await db.commit()

    resp = await http.get(f"{API}/limits/me", headers=owner)
    assert resp.status_code == 200
    body = resp.json()
    assert body["limit"] == 200 and body["active"] == 160 and body["sleeping"] == 4
    assert body["limit_warning"] is True and body["limit_reached"] is False

    # Fill to 100%: the block flag goes on.
    async with async_session_factory() as db:
        business = await db.scalar(select(Business).where(Business.owner_telegram_id == int(owner["X-Debug-Telegram-Id"])))
        assert business is not None
        for index in range(40):
            db.add(
                Client(
                    business_id=business.id,
                    first_name=f"x{index}",
                    qr_token=uuid.uuid4().hex,
                    promo_code=uuid.uuid4().hex[:12].upper(),
                    last_activity_at=RECENT,
                )
            )
        await db.commit()

    full = (await http.get(f"{API}/limits/me", headers=owner)).json()
    assert full["active"] == 200 and full["limit_reached"] is True
