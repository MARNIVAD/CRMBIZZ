"""Referral link screen: the link and QR code, click statistics, and the public click endpoint.

Pure checks (link, SVG, conversion) need no database. The endpoint checks need PostgreSQL (see conftest.py).
"""

from __future__ import annotations

import random
import uuid
from collections.abc import AsyncIterator

import httpx
import pytest

from app.services.referral_links import qr_svg, referral_link
from tests.promo_helpers import API, make_owner, needs_db

ADMIN_HEADERS = {"X-Debug-Telegram-Id": "999"}  # TELEGRAM_ADMIN_ID in conftest.py


def test_referral_link_has_bot_username_and_business_id() -> None:
    from app.core.config import settings

    business_id = uuid.uuid4()
    link = referral_link(business_id)
    # The username comes from settings (it differs per environment), so the test compares against settings, not a literal.
    assert link == f"https://t.me/{settings.TELEGRAM_BOT_USERNAME}?start=b_{business_id}"


def test_qr_svg_is_an_svg_document() -> None:
    svg = qr_svg(referral_link(uuid.uuid4()))
    assert svg.lstrip().startswith("<?xml") or svg.lstrip().startswith("<svg")
    assert "<svg" in svg and "</svg>" in svg


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()  # pooled connections belong to this test's event loop


async def _business_id(http: httpx.AsyncClient, headers: dict[str, str]) -> uuid.UUID:
    return uuid.UUID((await http.get(f"{API}/businesses/me", headers=headers)).json()["id"])


@needs_db
async def test_owner_gets_link_qr_and_zero_stats(http: httpx.AsyncClient) -> None:
    headers = await make_owner(http)
    business_id = await _business_id(http, headers)

    body = (await http.get(f"{API}/referral-links/me", headers=headers)).json()
    assert body["business_id"] == str(business_id)
    assert str(business_id) in body["referral_link"]
    assert "<svg" in body["qr_code_svg"]
    assert body["stats"] == {"total_clicks": 0, "total_clients": 0, "conversion_rate": 0.0}


@needs_db
async def test_click_is_counted_and_conversion_uses_qr_clients(http: httpx.AsyncClient) -> None:
    from app.core.database import async_session_factory
    from app.models.client import Client, ClientSource

    headers = await make_owner(http)
    business_id = await _business_id(http, headers)

    for source in ("link", "link", "qr", "qr"):
        resp = await http.post(f"{API}/track/click", json={"business_id": str(business_id), "source": source})
        assert resp.status_code == 201 and resp.json() == {"success": True}

    # One client came through the QR code, one was added by hand: only the first counts as attracted.
    async with async_session_factory() as session:
        session.add(
            Client(
                business_id=business_id,
                first_name="Пришла по QR",
                telegram_id=random.randint(10**9, 10**10),
                qr_token=uuid.uuid4().hex,
                promo_code=f"QR{uuid.uuid4().hex[:8].upper()}",
                source=ClientSource.QR_REGISTRATION.value,
            )
        )
        session.add(
            Client(
                business_id=business_id,
                first_name="Вручную",
                qr_token=uuid.uuid4().hex,
                promo_code=f"MN{uuid.uuid4().hex[:8].upper()}",
                source=ClientSource.MANUAL.value,
            )
        )
        await session.commit()

    stats = (await http.get(f"{API}/referral-links/me", headers=headers)).json()["stats"]
    assert stats == {"total_clicks": 4, "total_clients": 1, "conversion_rate": 25.0}


@needs_db
async def test_click_on_unknown_or_inactive_business_is_refused(http: httpx.AsyncClient) -> None:
    unknown = await http.post(f"{API}/track/click", json={"business_id": str(uuid.uuid4()), "source": "link"})
    assert unknown.status_code == 404

    bad_source = await http.post(f"{API}/track/click", json={"business_id": str(uuid.uuid4()), "source": "email"})
    assert bad_source.status_code == 422


@needs_db
async def test_non_owner_gets_403_on_my_link(http: httpx.AsyncClient) -> None:
    assert (await http.get(f"{API}/referral-links/me", headers=ADMIN_HEADERS)).status_code == 403
