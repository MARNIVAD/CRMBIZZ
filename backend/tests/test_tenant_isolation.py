"""Tenant isolation: the owner of the authenticated account is the only owner a request can act for.

The body of POST /businesses can no longer name the owner (the field is gone from the schema), so a
request without authentication is refused and a request with an authenticated owner always creates the
business for that owner. DB tests need PostgreSQL (see conftest.py).
"""

from __future__ import annotations

import random
import uuid
from collections.abc import AsyncIterator

import httpx
import pytest

from tests.promo_helpers import API, needs_db


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()  # pooled connections belong to this test's event loop


async def _owner_of(business_id: str) -> int:
    from sqlalchemy import select

    from app.core.database import async_session_factory
    from app.models.business import Business

    async with async_session_factory() as session:
        return int(await session.scalar(select(Business.owner_telegram_id).where(Business.id == uuid.UUID(business_id))))


@needs_db
async def test_create_business_without_authentication_is_401(http: httpx.AsyncClient) -> None:
    # No initData, no dev header: refused, even when the body tries to name an owner.
    resp = await http.post(f"{API}/businesses", json={"name": "Anon Shop", "owner_telegram_id": 999999999})
    assert resp.status_code == 401
    assert resp.json()["code"] == "invalid_telegram_auth"


@needs_db
async def test_owner_comes_from_auth_not_from_body(http: httpx.AsyncClient) -> None:
    authed_owner = random.randint(10**9, 10**10)
    headers = {"X-Debug-Telegram-Id": str(authed_owner)}

    resp = await http.post(
        f"{API}/businesses",
        json={"name": "Mine", "owner_telegram_id": 999999999},  # the body's value must be ignored
        headers=headers,
    )
    assert resp.status_code == 201
    business_id = resp.json()["id"]
    assert resp.json()["owner_telegram_id"] == authed_owner
    assert await _owner_of(business_id) == authed_owner  # the stored owner, not the body's value


@needs_db
async def test_owner_field_is_not_part_of_the_create_schema() -> None:
    from app.schemas.business import BusinessCreate

    assert "owner_telegram_id" not in BusinessCreate.model_fields


async def _owner_with_business(http: httpx.AsyncClient, name: str) -> dict[str, str]:
    """A business owner (dev header) that has a business; returns the headers."""
    headers = {"X-Debug-Telegram-Id": str(random.randint(10**9, 10**10))}
    assert (await http.post(f"{API}/businesses", json={"name": name}, headers=headers)).status_code == 201
    return headers


@needs_db
async def test_other_business_cannot_read_or_change_clients_campaigns_triggers(http: httpx.AsyncClient) -> None:
    a = await _owner_with_business(http, "Business A")
    b = await _owner_with_business(http, "Business B")

    client = (await http.post(f"{API}/clients", json={"first_name": "Секрет"}, headers=a)).json()
    campaign = (await http.post(f"{API}/campaigns", json={"name": "A only", "message_text": "x"}, headers=a)).json()
    trigger = (
        await http.post(
            f"{API}/triggers",
            json={"name": "A trigger", "trigger_type": "birthday", "message_template": "Hi {first_name}"},
            headers=a,
        )
    ).json()

    client_url, campaign_url, trigger_url = (
        f"{API}/clients/{client['id']}",
        f"{API}/campaigns/{campaign['id']}",
        f"{API}/triggers/{trigger['id']}",
    )
    # Business B reads, changes and deletes A's resources: every attempt is a plain 404.
    assert (await http.get(client_url, headers=b)).status_code == 404
    assert (await http.patch(client_url, json={"first_name": "X"}, headers=b)).status_code == 404
    assert (await http.delete(client_url, headers=b)).status_code == 404
    assert (await http.get(campaign_url, headers=b)).status_code == 404
    assert (await http.patch(campaign_url, json={"name": "X"}, headers=b)).status_code == 404
    assert (await http.delete(campaign_url, headers=b)).status_code == 404
    assert (await http.get(trigger_url, headers=b)).status_code == 404
    assert (await http.patch(trigger_url, json={"name": "X"}, headers=b)).status_code == 404
    assert (await http.delete(trigger_url, headers=b)).status_code == 404

    # A still has them, unchanged.
    assert (await http.get(client_url, headers=a)).json()["first_name"] == "Секрет"
    assert (await http.get(campaign_url, headers=a)).json()["name"] == "A only"


@needs_db
async def test_lists_show_only_own_business(http: httpx.AsyncClient) -> None:
    a = await _owner_with_business(http, "Business A")
    b = await _owner_with_business(http, "Business B")
    await http.post(f"{API}/clients", json={"first_name": "OnlyA"}, headers=a)
    await http.post(f"{API}/campaigns", json={"name": "OnlyA", "message_text": "x"}, headers=a)

    b_clients = (await http.get(f"{API}/clients", headers=b)).json()["items"]
    b_campaigns = (await http.get(f"{API}/campaigns", headers=b)).json()
    assert all(item["first_name"] != "OnlyA" for item in b_clients)
    assert all(item["name"] != "OnlyA" for item in b_campaigns)


@needs_db
async def test_other_business_cannot_attach_screenshot_to_foreign_invoice(http: httpx.AsyncClient) -> None:
    from decimal import Decimal

    from app.core.database import async_session_factory
    from app.models.invoice import Invoice, InvoiceStatus, Provider

    a = await _owner_with_business(http, "Business A")
    b = await _owner_with_business(http, "Business B")
    a_business_id = (await http.get(f"{API}/businesses/me", headers=a)).json()["id"]

    async with async_session_factory() as session:
        invoice = Invoice(
            id=uuid.uuid4(),
            business_id=uuid.UUID(a_business_id),
            provider=Provider.BANK_TRANSFER_VIETNAM.value,
            tariff="start",
            period_days=30,
            amount=Decimal("100.00"),
            currency="USD",
            status=InvoiceStatus.PENDING,
        )
        session.add(invoice)
        await session.commit()
        invoice_id = str(invoice.id)

    resp = await http.post(
        f"{API}/payments/upload_screenshot",
        json={"invoice_id": invoice_id, "screenshot_file_id": "FILE_B_TRIES"},
        headers=b,
    )
    assert resp.status_code == 404

    async with async_session_factory() as session:
        stored = await session.get(Invoice, uuid.UUID(invoice_id))
    assert stored is not None and stored.screenshot_file_id is None  # nothing was written to A's invoice
