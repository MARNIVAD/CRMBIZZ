"""Campaign delivery generates promo codes (PostgreSQL: see conftest.py)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy import select

from app.services import campaign_service
from app.services.telegram_client import SendOutcome, SendResult
from tests.promo_helpers import API, make_owner, needs_db

CLIENTS = (("OK", 8100001), ("Blocked", 8100002), ("Broken", 8100003))


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()


async def _deliver(campaign_id: str, sender: campaign_service.Sender) -> None:
    from app.core.database import async_session_factory
    from app.models.campaign import Campaign, CampaignStatus

    async with async_session_factory() as session:
        row = await session.get(Campaign, uuid.UUID(campaign_id))
        assert row is not None
        row.status = CampaignStatus.SENDING
        await session.commit()
    async with async_session_factory() as session:
        await campaign_service.deliver_campaign(session, uuid.UUID(campaign_id), sender=sender)


async def _logs(campaign_id: str) -> dict[str, object]:
    from app.core.database import async_session_factory
    from app.models.message_log import MessageLog

    async with async_session_factory() as session:
        rows = await session.scalars(select(MessageLog).where(MessageLog.source_id == uuid.UUID(campaign_id)))
        return {log.status.value: log for log in rows}


@needs_db
@pytest.mark.parametrize(
    ("message_text", "expected"),
    [("Скидка {promo_code}!", "Скидка {code}!"), ("Привет", "Привет\n\nТвой промокод: {code}")],
)
async def test_delivery_generates_sends_and_stores_the_code(
    http: httpx.AsyncClient, message_text: str, expected: str
) -> None:
    headers = await make_owner(http)
    for name, telegram_id in CLIENTS:
        await http.post(f"{API}/clients", json={"first_name": name, "telegram_id": telegram_id}, headers=headers)
    campaign = (await http.post(f"{API}/campaigns", json={"name": "c", "message_text": message_text}, headers=headers)).json()
    sent_texts: dict[int, str] = {}

    async def sender(_http: httpx.AsyncClient, chat_id: int, text: str) -> SendResult:
        sent_texts[chat_id] = text
        outcomes = {8100001: SendResult(SendOutcome.SENT, message_id=1), 8100002: SendResult(SendOutcome.BLOCKED)}
        return outcomes.get(chat_id, SendResult(SendOutcome.FAILED, error="timeout"))

    await _deliver(campaign["id"], sender)

    logs = await _logs(campaign["id"])
    ok = logs["sent"]
    code = ok.promo_code  # type: ignore[attr-defined]
    assert code is not None and len(code) == 4 and ok.is_redeemed is False  # type: ignore[attr-defined]
    assert sent_texts[8100001] == expected.format(code=code)
    assert logs["blocked"].promo_code is None and logs["failed"].promo_code is None  # type: ignore[attr-defined]

    redeem = await http.post(f"{API}/promos/redeem", json={"promo_code": code}, headers=headers)
    assert redeem.status_code == 200 and redeem.json()["client_name"] == "OK"


@needs_db
async def test_codes_are_distinct_inside_one_campaign(http: httpx.AsyncClient) -> None:
    headers = await make_owner(http)
    for n in range(25):
        await http.post(f"{API}/clients", json={"first_name": f"C{n}", "telegram_id": 8200000 + n}, headers=headers)
    campaign = (await http.post(f"{API}/campaigns", json={"name": "many", "message_text": "x"}, headers=headers)).json()

    async def sender(_http: httpx.AsyncClient, _chat_id: int, _text: str) -> SendResult:
        return SendResult(SendOutcome.SENT, message_id=1)

    await _deliver(campaign["id"], sender)

    from app.core.database import async_session_factory
    from app.models.message_log import MessageLog

    async with async_session_factory() as session:
        codes = list(await session.scalars(select(MessageLog.promo_code).where(MessageLog.source_id == uuid.UUID(campaign["id"]))))
    assert len(codes) == 25 and None not in codes and len(set(codes)) == 25
