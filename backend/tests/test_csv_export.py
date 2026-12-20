"""CSV export of clients and invoices: tenant isolation, authentication, and the route order.

A business owner sees only the rows of their own business. Without authentication the export is refused.
The DB tests need PostgreSQL (see conftest.py) and write only to the test database.
"""

from __future__ import annotations

import csv
import io
import random
import uuid
from collections.abc import AsyncIterator
from decimal import Decimal

import httpx
import pytest

from app.models.client import Client, ClientSource
from app.models.invoice import Invoice, InvoiceStatus, Provider
from tests.promo_helpers import API, make_owner, needs_db

CLIENT_HEADER = ["id", "first_name", "last_name", "phone", "telegram_username", "created_at"]
INVOICE_HEADER = ["id", "amount", "status", "created_at"]


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()  # pooled connections belong to this test's event loop


def _rows(text: str) -> list[list[str]]:
    """Parse a CSV body. The UTF-8 BOM (for Excel) is stripped first."""
    return list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))


async def _business_id(http: httpx.AsyncClient, headers: dict[str, str]) -> uuid.UUID:
    return uuid.UUID((await http.get(f"{API}/businesses/me", headers=headers)).json()["id"])


async def _add_client(business_id: uuid.UUID, first_name: str) -> None:
    from app.core.database import async_session_factory

    async with async_session_factory() as session:
        session.add(
            Client(
                business_id=business_id,
                first_name=first_name,
                last_name="Тест",
                phone=f"+7900{random.randint(1000000, 9999999)}",
                telegram_username=None,
                telegram_id=random.randint(10**9, 10**10),
                qr_token=uuid.uuid4().hex,
                promo_code=f"E{uuid.uuid4().hex[:8].upper()}",
                source=ClientSource.MANUAL.value,
            )
        )
        await session.commit()


async def _add_invoice(business_id: uuid.UUID, amount: str, status: InvoiceStatus) -> None:
    from app.core.database import async_session_factory

    async with async_session_factory() as session:
        session.add(
            Invoice(
                business_id=business_id,
                provider=Provider.BANK_TRANSFER_VIETNAM.value,
                tariff="start",
                period_days=30,
                amount=Decimal(amount),
                currency="RUB",
                status=status,
            )
        )
        await session.commit()


@needs_db
async def test_clients_export_contains_only_own_business(http: httpx.AsyncClient) -> None:
    a = await make_owner(http)
    b = await make_owner(http)
    a_id = await _business_id(http, a)
    b_id = await _business_id(http, b)
    await _add_client(a_id, "Аня-из-А")
    await _add_client(b_id, "Боря-из-Б")

    resp = await http.get(f"{API}/clients/export", headers=a)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert "attachment" in resp.headers["content-disposition"]
    assert resp.headers["content-disposition"].startswith('attachment; filename="clients_')

    rows = _rows(resp.text)
    assert rows[0] == CLIENT_HEADER
    names = [r[1] for r in rows[1:]]
    assert "Аня-из-А" in names
    assert "Боря-из-Б" not in names  # the other business's client never leaks into this file


@needs_db
async def test_invoices_export_contains_only_own_business(http: httpx.AsyncClient) -> None:
    a = await make_owner(http)
    b = await make_owner(http)
    a_id = await _business_id(http, a)
    b_id = await _business_id(http, b)
    await _add_invoice(a_id, "1234.50", InvoiceStatus.PAID)
    await _add_invoice(b_id, "9999.00", InvoiceStatus.FAILED)

    resp = await http.get(f"{API}/invoices/export", headers=a)
    assert resp.status_code == 200
    rows = _rows(resp.text)
    assert rows[0] == INVOICE_HEADER
    amounts = [r[1] for r in rows[1:]]
    assert "1234.50" in amounts  # two decimals, dot separator: Excel and Sheets read it as a number
    assert "9999.00" not in amounts
    statuses = {r[2] for r in rows[1:]}
    assert statuses <= {"paid", "pending", "failed", "awaiting_verification", "refunded", "rejected", "manual_review"}


@needs_db
async def test_export_without_authentication_is_401(http: httpx.AsyncClient) -> None:
    assert (await http.get(f"{API}/clients/export")).status_code == 401
    assert (await http.get(f"{API}/invoices/export")).status_code == 401


@needs_db
async def test_empty_business_gets_header_only(http: httpx.AsyncClient) -> None:
    headers = await make_owner(http)
    rows = _rows((await http.get(f"{API}/clients/export", headers=headers)).text)
    assert rows == [CLIENT_HEADER]  # no data rows, but a valid CSV with the column names


@needs_db
async def test_export_route_is_not_mistaken_for_a_client_id(http: httpx.AsyncClient) -> None:
    # /clients/export must reach the export handler. If /{client_id} came first, "export" would fail as a UUID (422).
    headers = await make_owner(http)
    resp = await http.get(f"{API}/clients/export", headers=headers)
    assert resp.status_code == 200
    assert resp.status_code != 422
