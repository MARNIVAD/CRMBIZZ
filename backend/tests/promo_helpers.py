"""Helpers shared by the promo-code tests (PostgreSQL only: see conftest.py)."""

from __future__ import annotations

import os
import random
import uuid

import httpx
import pytest

API = "/api/v1"
needs_db = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="set TEST_DATABASE_URL to run")


def random_code() -> str:
    """A valid 4-character code (alphabet of ``app.services.codes``)."""
    return random.choice("ABCDEFGHJKMNPQRSTUVWXYZ") + "".join(random.choices("23456789", k=3))


async def make_owner(http: httpx.AsyncClient) -> dict[str, str]:
    """Register a business owner; returns the debug-auth headers."""
    headers = {"X-Debug-Telegram-Id": str(random.randint(10**9, 10**10))}
    assert (await http.post(f"{API}/businesses", json={"name": "Promo Shop"}, headers=headers)).status_code == 201
    return headers


async def add_sent_message(http: httpx.AsyncClient, headers: dict[str, str], code: str | None) -> str:
    """A client + a campaign + one *sent* campaign message carrying ``code``; returns the campaign name."""
    from app.core.database import async_session_factory
    from app.models.message_log import MessageLog, MessageStatus, SourceType

    client = (await http.post(f"{API}/clients", json={"first_name": "Анна", "last_name": "Иванова"}, headers=headers)).json()
    campaign = (await http.post(f"{API}/campaigns", json={"name": "Зимняя акция", "message_text": "x"}, headers=headers)).json()
    async with async_session_factory() as session:
        session.add(
            MessageLog(
                business_id=uuid.UUID(client["business_id"]),
                client_id=uuid.UUID(client["id"]),
                source_type=SourceType.CAMPAIGN,
                source_id=uuid.UUID(campaign["id"]),
                status=MessageStatus.SENT,
                promo_code=code,
            )
        )
        await session.commit()
    return str(campaign["name"])
