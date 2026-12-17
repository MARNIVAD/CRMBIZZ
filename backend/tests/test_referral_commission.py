"""Referral commission: calculated and stored when an invoice becomes paid. The DB tests need PostgreSQL."""

from __future__ import annotations

import random
import uuid
from collections.abc import AsyncIterator
from decimal import Decimal

import httpx
import pytest

from app.models.invoice import InvoiceStatus, Provider
from app.services.referral_commission import commission_for
from tests.promo_helpers import API, make_owner, needs_db

ADMIN_HEADERS = {"X-Debug-Telegram-Id": "999"}  # TELEGRAM_ADMIN_ID in conftest.py


def test_commission_is_percent_of_amount() -> None:
    assert commission_for(Decimal("1000.00"), 20) == Decimal("200.00")
    assert commission_for(Decimal("250000.00"), 20) == Decimal("50000.00")


def test_commission_is_rounded_half_up_to_kopecks() -> None:
    # 20% of 0.07 is 0.014 -> 0.01; 20% of 0.13 is 0.026 -> 0.03
    assert commission_for(Decimal("0.07"), 20) == Decimal("0.01")
    assert commission_for(Decimal("0.13"), 20) == Decimal("0.03")


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()  # pooled connections belong to this test's event loop


async def _referred_invoice(http: httpx.AsyncClient, amount: str) -> tuple[uuid.UUID, dict[str, str], str]:
    """Referrer with a claimed code, a referred business and an invoice awaiting verification.

    Returns (invoice_id, referrer_headers, referred_business_id).
    """
    from app.core.database import async_session_factory
    from app.models.invoice import Invoice, InvoiceStatus, Provider

    referrer = await make_owner(http)
    code = "C" + "".join(random.choices("23456789ABCDEFGHJKMNPQRSTUVWXYZ", k=4))
    assert (await http.patch(f"{API}/referrals/me", json={"referral_code": code}, headers=referrer)).status_code == 200

    headers = {"X-Debug-Telegram-Id": str(random.randint(10**9, 10**10))}
    signup = await http.post(f"{API}/businesses", json={"name": "Referred", "referral_code": code}, headers=headers)
    assert signup.status_code == 201
    business_id = uuid.UUID(signup.json()["id"])

    async with async_session_factory() as session:
        invoice = Invoice(
            id=uuid.uuid4(),
            business_id=business_id,
            provider=Provider.BANK_TRANSFER_VIETNAM.value,
            tariff="start",
            period_days=30,
            amount=Decimal(amount),
            currency="USD",
            status=InvoiceStatus.AWAITING_VERIFICATION,
        )
        session.add(invoice)
        await session.commit()
        return invoice.id, referrer, str(business_id)


async def _approve(http: httpx.AsyncClient, invoice_id: uuid.UUID) -> httpx.Response:
    return await http.post(
        f"{API}/admin/verify_invoice/{invoice_id}",
        json={"admin_telegram_id": 999, "action": "approve"},
        headers=ADMIN_HEADERS,
    )


@needs_db
async def test_approval_stores_commission_and_balance_uses_it(http: httpx.AsyncClient) -> None:
    from app.core.database import async_session_factory
    from app.models.invoice import Invoice

    invoice_id, referrer, _ = await _referred_invoice(http, "1000.00")

    approved = await _approve(http, invoice_id)
    assert approved.status_code == 200 and approved.json()["status"] == "paid"

    async with async_session_factory() as session:
        invoice = await session.get(Invoice, invoice_id)
    assert invoice is not None and invoice.commission_amount == Decimal("200.00")

    overview = (await http.get(f"{API}/referrals/me", headers=referrer)).json()
    assert overview["balance"] == 200.0
    assert overview["paid_subscriptions"] == 1


@needs_db
async def test_business_without_referrer_gets_no_commission(http: httpx.AsyncClient) -> None:
    from app.core.database import async_session_factory
    from app.models.invoice import Invoice

    headers = await make_owner(http)  # registered without a referral code
    business_id = uuid.UUID((await http.get(f"{API}/businesses/me", headers=headers)).json()["id"])

    async with async_session_factory() as session:
        invoice = Invoice(
            id=uuid.uuid4(),
            business_id=business_id,
            provider=Provider.BANK_TRANSFER_VIETNAM.value,
            tariff="start",
            period_days=30,
            amount=Decimal("1000.00"),
            currency="USD",
            status=InvoiceStatus.AWAITING_VERIFICATION,
        )
        session.add(invoice)
        await session.commit()
        invoice_id = invoice.id

    assert (await _approve(http, invoice_id)).status_code == 200

    async with async_session_factory() as session:
        stored = await session.get(Invoice, invoice_id)
    assert stored is not None and stored.commission_amount is None


@needs_db
async def test_commission_is_not_recalculated_on_second_call(http: httpx.AsyncClient) -> None:
    from app.core.database import async_session_factory
    from app.models.invoice import Invoice
    from app.services.referral_commission import calculate_and_save_commission

    invoice_id, _, _ = await _referred_invoice(http, "1000.00")
    assert (await _approve(http, invoice_id)).status_code == 200

    async with async_session_factory() as session:
        again = await calculate_and_save_commission(session, invoice_id)
        await session.commit()
        stored = await session.get(Invoice, invoice_id)
    assert again == Decimal("200.00") and stored is not None and stored.commission_amount == Decimal("200.00")
