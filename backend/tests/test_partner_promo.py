"""Partner promo code: the 10% discount for 3 months, granted once, and the partner attachment.

PostgreSQL only (see conftest.py); writes go to TEST_DATABASE_URL only.
"""

from __future__ import annotations

import random
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest

from tests.promo_helpers import API, make_owner, needs_db


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()


async def _partner_with_code(http: httpx.AsyncClient) -> tuple[dict[str, str], str]:
    """A business that owns a claimed referral code (its partner promo code). Returns (headers, code)."""
    headers = await make_owner(http)
    code = "P" + "".join(random.choices("23456789ABCDEFGHJKMNPQRSTUVWXYZ", k=5))
    assert (await http.patch(f"{API}/referrals/me", json={"referral_code": code}, headers=headers)).status_code == 200
    return headers, code


async def _load_business(owner_headers: dict[str, str]) -> Any:
    from sqlalchemy import select

    from app.core.database import async_session_factory
    from app.models.business import Business

    owner = int(owner_headers["X-Debug-Telegram-Id"])
    async with async_session_factory() as session:
        return await session.scalar(select(Business).where(Business.owner_telegram_id == owner))


@needs_db
async def test_valid_code_grants_ten_percent_for_three_months_and_attaches_the_partner(http: httpx.AsyncClient) -> None:
    partner_headers, code = await _partner_with_code(http)
    client_headers = await make_owner(http)

    resp = await http.post(f"{API}/promo/validate", json={"promo_code": code}, headers=client_headers)

    assert resp.status_code == 200
    body = resp.json()
    assert body["discount_percent"] == 10.0
    assert body["discount_months"] == 3

    business = await _load_business(client_headers)
    partner = await _load_business(partner_headers)
    assert business is not None and partner is not None
    assert business.discount_ends_at is not None
    assert business.referred_by_id == partner.id
    assert business.referred_at is not None


@needs_db
async def test_discount_is_granted_only_once(http: httpx.AsyncClient) -> None:
    _, code = await _partner_with_code(http)
    client_headers = await make_owner(http)

    first = await http.post(f"{API}/promo/validate", json={"promo_code": code}, headers=client_headers)
    assert first.status_code == 200
    again = await http.post(f"{API}/promo/validate", json={"promo_code": code}, headers=client_headers)

    assert again.status_code == 409
    assert again.json()["code"] == "partner_promo_already_used"


@needs_db
async def test_unknown_code_is_refused(http: httpx.AsyncClient) -> None:
    client_headers = await make_owner(http)

    resp = await http.post(f"{API}/promo/validate", json={"promo_code": "NOPE999"}, headers=client_headers)

    assert resp.status_code == 400
    assert resp.json()["code"] == "invalid_partner_promo"


@needs_db
async def test_a_business_cannot_be_its_own_partner(http: httpx.AsyncClient) -> None:
    headers, code = await _partner_with_code(http)

    resp = await http.post(f"{API}/promo/validate", json={"promo_code": code}, headers=headers)

    assert resp.status_code == 400
    assert resp.json()["code"] == "invalid_partner_promo"


@needs_db
async def test_existing_attachment_is_kept_when_the_code_is_applied(http: httpx.AsyncClient) -> None:
    """A business attached at sign-up keeps its partner; the discount still applies once."""
    from app.core.database import async_session_factory
    from app.models.business import Business

    first_partner_headers, first_code = await _partner_with_code(http)
    _, second_code = await _partner_with_code(http)

    headers = {"X-Debug-Telegram-Id": str(random.randint(10**9, 10**10))}
    signup = await http.post(f"{API}/businesses", json={"name": "Signed", "referral_code": first_code}, headers=headers)
    assert signup.status_code == 201
    business_id = uuid.UUID(signup.json()["id"])
    first_partner = await _load_business(first_partner_headers)
    assert first_partner is not None

    resp = await http.post(f"{API}/promo/validate", json={"promo_code": second_code}, headers=headers)
    assert resp.status_code == 200

    async with async_session_factory() as session:
        business = await session.get(Business, business_id)
    assert business is not None
    assert business.referred_by_id == first_partner.id  # not overwritten by the second code
    assert business.discount_ends_at is not None


@needs_db
async def test_discount_reduces_the_partner_commission_end_to_end(http: httpx.AsyncClient) -> None:
    """The discounted client pays 90%; the partner's 20% commission is taken from that amount."""
    from app.core.database import async_session_factory
    from app.models.invoice import Invoice, InvoiceStatus, Provider
    from app.services.referral_commission import calculate_and_save_commission

    _, code = await _partner_with_code(http)
    client_headers = await make_owner(http)
    applied = await http.post(f"{API}/promo/validate", json={"promo_code": code}, headers=client_headers)
    assert applied.status_code == 200

    business = await _load_business(client_headers)
    assert business is not None
    async with async_session_factory() as session:
        invoice = Invoice(
            business_id=business.id,
            provider=Provider.BANK_TRANSFER_VIETNAM.value,
            tariff="start",
            period_days=30,
            amount=Decimal("1000.00"),
            currency="USD",
            status=InvoiceStatus.PAID,
        )
        session.add(invoice)
        await session.flush()
        commission = await calculate_and_save_commission(session, invoice.id)
        await session.commit()

    assert commission == Decimal("180.00")  # 20% of 900 (1000 minus the 10% discount)


def test_discount_window_is_three_months() -> None:
    from datetime import UTC, datetime

    from app.services.partner_promo import discount_window

    now = datetime(2026, 12, 22, tzinfo=UTC)
    assert discount_window(now) == now + timedelta(days=90)
