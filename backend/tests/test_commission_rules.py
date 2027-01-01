"""MVP commission rules: the 12-payment cap, the 3-month discount window, and the one-path partner attachment.

The pure rules run without a database. The cap and the discount window run against PostgreSQL (see conftest.py).
"""

from __future__ import annotations

import random
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest

from app.services.partner_promo import discount_window
from app.services.referral_commission import MAX_COMMISSIONS_PER_BUSINESS, DISCOUNT_MONTHS
from tests.promo_helpers import API, make_owner, needs_db

# --- pure rules ----------------------------------------------------------------------------------------------------


def test_cap_is_twelve_commissions_per_business() -> None:
    assert MAX_COMMISSIONS_PER_BUSINESS == 12


def test_discount_is_three_calendar_months_from_applying_the_code() -> None:
    applied = datetime(2026, 1, 15, tzinfo=UTC)
    # 3 months of 30 days, the MVP rule (no 30d/year cycle model yet).
    assert discount_window(applied) == applied + timedelta(days=DISCOUNT_MONTHS * 30)
    assert discount_window(applied) == applied + timedelta(days=90)


# --- database --------------------------------------------------------------------------------------------------------


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()


async def _partner_with_code(http: httpx.AsyncClient) -> tuple[dict[str, str], str]:
    headers = await make_owner(http)
    code = "Q" + "".join(random.choices("23456789ABCDEFGHJKMNPQRSTUVWXYZ", k=6))
    assert (await http.patch(f"{API}/referrals/me", json={"referral_code": code}, headers=headers)).status_code == 200
    return headers, code


async def _business_row(headers: dict[str, str]):  # type: ignore[no-untyped-def]
    from sqlalchemy import select

    from app.core.database import async_session_factory
    from app.models.business import Business

    async with async_session_factory() as session:
        return await session.scalar(
            select(Business).where(Business.owner_telegram_id == int(headers["X-Debug-Telegram-Id"]))
        )


async def _paid_invoice(business_id: uuid.UUID, amount: str = "1000.00"):  # type: ignore[no-untyped-def]
    """A paid invoice for ``business_id`` in its own session; returns its id."""
    from app.core.database import async_session_factory
    from app.models.invoice import Invoice, InvoiceStatus, Provider
    from app.models.base import utcnow

    async with async_session_factory() as session:
        invoice = Invoice(
            business_id=business_id,
            provider=Provider.BANK_TRANSFER_VIETNAM.value,
            tariff="start",
            period_days=30,
            amount=Decimal(amount),
            currency="USD",
            status=InvoiceStatus.PAID,
            paid_at=utcnow(),
        )
        session.add(invoice)
        await session.commit()
        return invoice.id


async def _commission(invoice_id: uuid.UUID) -> Decimal | None:
    from app.core.database import async_session_factory
    from app.services.referral_commission import calculate_and_save_commission

    async with async_session_factory() as session:
        value = await calculate_and_save_commission(session, invoice_id)
        await session.commit()
        return value


@needs_db
async def test_twelfth_payment_earns_commission_and_thirteenth_earns_zero(http: httpx.AsyncClient) -> None:
    partner_headers, code = await _partner_with_code(http)
    client_headers = await make_owner(http)
    assert (await http.post(f"{API}/promo/validate", json={"promo_code": code}, headers=client_headers)).status_code == 200
    business = await _business_row(client_headers)
    assert business is not None

    amounts = []
    for _ in range(MAX_COMMISSIONS_PER_BUSINESS):
        amounts.append(await _commission(await _paid_invoice(business.id)))
    thirteenth = await _commission(await _paid_invoice(business.id))

    # 11 earlier payments and the 12th: each carries a real commission (20% of 900, after the 10% discount).
    assert all(value == Decimal("180.00") for value in amounts)
    # The 13th paid invoice of the same business earns the partner nothing.
    assert thirteenth == Decimal("0.00")


@needs_db
async def test_commission_is_not_recalculated_after_the_cap_is_reached(http: httpx.AsyncClient) -> None:
    _, code = await _partner_with_code(http)
    client_headers = await make_owner(http)
    await http.post(f"{API}/promo/validate", json={"promo_code": code}, headers=client_headers)
    business = await _business_row(client_headers)
    assert business is not None
    for _ in range(MAX_COMMISSIONS_PER_BUSINESS):
        await _commission(await _paid_invoice(business.id))
    thirteenth_id = await _paid_invoice(business.id)

    first = await _commission(thirteenth_id)
    second = await _commission(thirteenth_id)

    assert first == Decimal("0.00") and second == Decimal("0.00")


@needs_db
async def test_discount_expires_after_three_months_and_full_price_counts(http: httpx.AsyncClient) -> None:
    """Once the 3-month window is over, a payment is commissioned on the full amount, not the discounted one."""
    from sqlalchemy import update

    from app.core.database import async_session_factory
    from app.models.business import Business

    _, code = await _partner_with_code(http)
    client_headers = await make_owner(http)
    await http.post(f"{API}/promo/validate", json={"promo_code": code}, headers=client_headers)
    business = await _business_row(client_headers)
    assert business is not None

    # Move the window into the past (as if 3 months have passed since the code was applied).
    async with async_session_factory() as session:
        await session.execute(
            update(Business)
            .where(Business.id == business.id)
            .values(discount_ends_at=datetime(2020, 1, 1, tzinfo=UTC))
        )
        await session.commit()

    invoice_id = await _paid_invoice(business.id, amount="1000.00")
    # 20% of the full 1000 (no discount any more), not 20% of 900.
    assert await _commission(invoice_id) == Decimal("200.00")


@needs_db
async def test_both_attach_paths_refuse_an_unknown_partner_the_same_way(http: httpx.AsyncClient) -> None:
    """The referral-code path and the PART-id path share one check: an unknown partner gives InvalidPartnerPromo."""
    import uuid as _uuid

    from app.core.database import async_session_factory
    from app.core.exceptions import InvalidPartnerPromo
    from app.models.business import Business
    from app.services import partner_promo

    headers = await make_owner(http)
    business = await _business_row(headers)
    assert business is not None

    unknown_code = await http.post(f"{API}/promo/validate", json={"promo_code": "NOSUCH1"}, headers=headers)
    assert unknown_code.status_code == 400 and unknown_code.json()["code"] == "invalid_partner_promo"

    async with async_session_factory() as session:
        locked = await session.get(Business, business.id)
        assert locked is not None
        try:
            await partner_promo.attach_partner_by_id(session, locked, _uuid.uuid4())
        except InvalidPartnerPromo:
            pass
        else:  # pragma: no cover - the test would fail below
            raise AssertionError("an unknown partner id must be refused")
