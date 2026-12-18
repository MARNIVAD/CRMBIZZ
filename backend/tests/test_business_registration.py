"""POST /businesses with an optional partner (referral) code. DB tests need PostgreSQL."""

from __future__ import annotations

import random
import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy import select

from app.models.business import Business
from tests.promo_helpers import API, make_owner, needs_db


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()  # pooled connections belong to this test's event loop


def _headers() -> dict[str, str]:
    return {"X-Debug-Telegram-Id": str(random.randint(10**9, 10**10))}


async def _reseller_code(http: httpx.AsyncClient) -> str:
    """A business that has claimed its own referral code (the partner)."""
    headers = await make_owner(http)
    code = "P" + "".join(random.choices("23456789ABCDEFGHJKMNPQRSTUVWXYZ", k=6))
    assert (await http.patch(f"{API}/referrals/me", json={"referral_code": code}, headers=headers)).status_code == 200
    return code


async def _business_of(telegram_id: str) -> Business | None:
    from app.core.database import async_session_factory

    async with async_session_factory() as session:
        return await session.scalar(select(Business).where(Business.owner_telegram_id == int(telegram_id)))


@needs_db
async def test_valid_partner_code_sets_referrer(http: httpx.AsyncClient) -> None:
    partner = await make_owner(http)
    code = "P" + "".join(random.choices("23456789ABCDEFGHJKMNPQRSTUVWXYZ", k=6))
    assert (await http.patch(f"{API}/referrals/me", json={"referral_code": code}, headers=partner)).status_code == 200
    partner_business = await _business_of(partner["X-Debug-Telegram-Id"])
    assert partner_business is not None

    headers = _headers()
    response = await http.post(f"{API}/businesses", json={"name": "Partner Client", "referral_code": code}, headers=headers)

    assert response.status_code == 201
    assert response.json()["name"] == "Partner Client"
    stored = await _business_of(headers["X-Debug-Telegram-Id"])
    assert stored is not None
    assert stored.referred_by_id == partner_business.id  # the link points at the partner, not at anyone else


@needs_db
async def test_lowercase_and_spaces_are_normalised(http: httpx.AsyncClient) -> None:
    code = await _reseller_code(http)
    headers = _headers()
    response = await http.post(
        f"{API}/businesses", json={"name": "Spaced", "referral_code": f"  {code.lower()}  "}, headers=headers
    )
    assert response.status_code == 201
    stored = await _business_of(headers["X-Debug-Telegram-Id"])
    assert stored is not None and stored.referred_by_id is not None


@needs_db
async def test_unknown_partner_code_is_400_with_russian_message(http: httpx.AsyncClient) -> None:
    headers = _headers()
    response = await http.post(
        f"{API}/businesses", json={"name": "No Partner", "referral_code": "NOSUCH99"}, headers=headers
    )
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_referral_code"
    assert response.json()["detail"] == "Промокод не найден"
    assert await _business_of(headers["X-Debug-Telegram-Id"]) is None  # nothing was created


@needs_db
@pytest.mark.parametrize("referral_code", [None, "", "   "])
async def test_missing_or_empty_code_creates_business_without_referrer(
    http: httpx.AsyncClient, referral_code: str | None
) -> None:
    headers = _headers()
    body: dict[str, object] = {"name": "Direct"}
    if referral_code is not None:
        body["referral_code"] = referral_code
    response = await http.post(f"{API}/businesses", json=body, headers=headers)

    assert response.status_code == 201
    stored = await _business_of(headers["X-Debug-Telegram-Id"])
    assert stored is not None and stored.referred_by_id is None


@needs_db
async def test_name_is_required(http: httpx.AsyncClient) -> None:
    response = await http.post(f"{API}/businesses", json={"referral_code": "X"}, headers=_headers())
    assert response.status_code == 422


@needs_db
async def test_created_business_has_a_uuid_id(http: httpx.AsyncClient) -> None:
    response = await http.post(f"{API}/businesses", json={"name": "Shape"}, headers=_headers())
    assert response.status_code == 201
    uuid.UUID(response.json()["id"])  # raises if malformed
