"""POST /promos/redeem and promo rendering. The DB tests need PostgreSQL (row locks): see conftest.py."""

from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncIterator

import httpx
import pytest

from app.services.campaign_service import render_message
from tests.promo_helpers import API, add_sent_message, make_owner, needs_db, random_code


def test_placeholder_is_replaced_everywhere() -> None:
    assert render_message("Скидка {promo_code}! Код {promo_code}", "A7X2") == "Скидка A7X2! Код A7X2"


def test_code_is_appended_when_there_is_no_placeholder() -> None:
    assert render_message("Привет", "A7X2") == "Привет\n\nТвой промокод: A7X2"


def test_other_braces_do_not_break_rendering() -> None:
    assert render_message("{first_name}, держи {promo_code}", "K2M9") == "{first_name}, держи K2M9"


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()  # pooled connections belong to this test's event loop


@needs_db
async def test_redeem_success_then_conflict(http: httpx.AsyncClient) -> None:
    headers, code = await make_owner(http), random_code()
    campaign_name = await add_sent_message(http, headers, code)

    first = await http.post(f"{API}/promos/redeem", json={"promo_code": code}, headers=headers)
    assert first.status_code == 200
    body = first.json()
    assert body["success"] is True and body["client_name"] == "Анна Иванова" and body["campaign_name"] == campaign_name
    assert body["redeemed_at"]

    again = await http.post(f"{API}/promos/redeem", json={"promo_code": code}, headers=headers)
    assert again.status_code == 409 and again.json()["code"] == "promo_code_already_redeemed"


@needs_db
async def test_unknown_code_and_input_validation(http: httpx.AsyncClient) -> None:
    headers = await make_owner(http)
    missing = await http.post(f"{API}/promos/redeem", json={"promo_code": "ZZZZ"}, headers=headers)
    assert missing.status_code == 404 and missing.json()["code"] == "promo_code_not_found"
    for bad in ("", "ABC", "ABCDE"):
        assert (await http.post(f"{API}/promos/redeem", json={"promo_code": bad}, headers=headers)).status_code == 422


@needs_db
async def test_code_is_case_insensitive_and_trimmed(http: httpx.AsyncClient) -> None:
    headers, code = await make_owner(http), random_code()
    await add_sent_message(http, headers, code)
    assert (await http.post(f"{API}/promos/redeem", json={"promo_code": f" {code.lower()}"}, headers=headers)).status_code == 200


@needs_db
async def test_another_business_cannot_redeem_my_code(http: httpx.AsyncClient) -> None:
    mine, theirs, code = await make_owner(http), await make_owner(http), random_code()
    await add_sent_message(http, mine, code)
    stolen = await http.post(f"{API}/promos/redeem", json={"promo_code": code}, headers=theirs)
    assert stolen.status_code == 404  # looks exactly like an unknown code
    assert (await http.post(f"{API}/promos/redeem", json={"promo_code": code}, headers=mine)).status_code == 200


@needs_db
async def test_same_code_in_two_businesses_is_allowed(http: httpx.AsyncClient) -> None:
    a, b, code = await make_owner(http), await make_owner(http), random_code()
    await add_sent_message(http, a, code)
    await add_sent_message(http, b, code)
    assert (await http.post(f"{API}/promos/redeem", json={"promo_code": code}, headers=a)).status_code == 200
    assert (await http.post(f"{API}/promos/redeem", json={"promo_code": code}, headers=b)).status_code == 200


@needs_db
async def test_access_control(http: httpx.AsyncClient) -> None:
    body = {"promo_code": "ABCD"}
    assert (await http.post(f"{API}/promos/redeem", json=body)).status_code == 401
    nobody = {"X-Debug-Telegram-Id": str(random.randint(10**9, 10**10))}
    assert (await http.post(f"{API}/promos/redeem", json=body, headers=nobody)).status_code == 404
    assert (await http.post(f"{API}/promos/redeem", json=body, headers={"X-Debug-Telegram-Id": "999"})).status_code == 403


@needs_db
async def test_parallel_redeems_succeed_exactly_once(http: httpx.AsyncClient) -> None:
    headers, code = await make_owner(http), random_code()
    await add_sent_message(http, headers, code)
    calls = [http.post(f"{API}/promos/redeem", json={"promo_code": code}, headers=headers) for _ in range(8)]
    answers = await asyncio.gather(*calls)
    assert sorted(r.status_code for r in answers) == [200] + [409] * 7
