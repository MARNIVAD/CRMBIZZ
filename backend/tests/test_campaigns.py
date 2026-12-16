"""Unit tests of campaign sending that need no database and no Telegram."""

from __future__ import annotations

import uuid
from datetime import date

import httpx
import pytest

from app.core.exceptions import InvalidSegmentFilter
from app.services import telegram_client
from app.services.segment import segment_query, validate_segment_filter
from app.services.telegram_client import SendOutcome

BUSINESS = uuid.uuid4()
TODAY = date(2026, 12, 15)


def _sql(segment_filter: dict[str, object]) -> str:
    return str(segment_query(BUSINESS, segment_filter, today=TODAY).compile(compile_kwargs={"literal_binds": True}))


def test_empty_filter_selects_the_whole_business() -> None:
    where = _sql({}).split("WHERE", 1)[1].split("ORDER BY", 1)[0]  # the SELECT list mentions every column
    assert "clients.business_id" in where and "status" not in where and "last_visit" not in where


def test_status_filter() -> None:
    assert "clients.status = 'active'" in _sql({"status": "active"})


@pytest.mark.parametrize(
    ("raw", "fragment"),
    [
        (">30", "last_visit < '2026-11-15'"),
        (">=30", "last_visit <= '2026-11-15'"),
        ("<7", "last_visit > '2026-12-08'"),
        ("<=7", "last_visit >= '2026-12-08'"),
        ("14", "last_visit = '2026-12-01'"),
        (14, "last_visit = '2026-12-01'"),
        ("> 30", "last_visit < '2026-11-15'"),
    ],
)
def test_days_since_visit_flips_the_comparison(raw: object, fragment: str) -> None:
    assert fragment in _sql({"days_since_visit": raw})


@pytest.mark.parametrize(
    "bad",
    [
        {"unknown": 1},
        {"status": "active", "tag": "x"},
        {"status": "deleted"},
        {"status": None},
        {"days_since_visit": "soon"},
        {"days_since_visit": "-5"},
        {"days_since_visit": ">"},
        {"days_since_visit": True},
        {"days_since_visit": None},
    ],
)
def test_unsupported_filters_are_rejected_not_ignored(bad: dict[str, object]) -> None:
    with pytest.raises(InvalidSegmentFilter):
        validate_segment_filter(bad)


def _client(handler: httpx.MockTransport) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=handler)


async def test_send_ok_returns_message_id() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"], seen["body"] = str(request.url), request.content
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 77}})

    async with _client(httpx.MockTransport(handler)) as http:
        result = await telegram_client.send_message(http, 42, "hi")
    assert (result.outcome, result.message_id) == (SendOutcome.SENT, 77)
    assert str(seen["url"]).endswith("/sendMessage")
    assert b'"chat_id":42' in seen["body"] and b'"text":"hi"' in seen["body"]  # type: ignore[operator]


@pytest.mark.parametrize(
    ("status", "outcome"),
    [(403, SendOutcome.BLOCKED), (400, SendOutcome.FAILED), (429, SendOutcome.FAILED), (500, SendOutcome.FAILED)],
)
async def test_error_statuses_map_to_outcomes(status: int, outcome: SendOutcome) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"ok": False, "description": "Forbidden: bot was blocked by the user"})

    async with _client(httpx.MockTransport(handler)) as http:
        assert (await telegram_client.send_message(http, 1, "x")).outcome is outcome


async def test_timeout_and_network_errors_never_raise_and_never_leak_the_token() -> None:
    from app.core.config import settings

    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot connect to {request.url}", request=request)

    async with _client(httpx.MockTransport(timeout)) as http:
        slow = await telegram_client.send_message(http, 1, "x")
    async with _client(httpx.MockTransport(refused)) as http:
        down = await telegram_client.send_message(http, 1, "x")

    assert (slow.outcome, slow.error) == (SendOutcome.FAILED, "timeout")
    assert down.outcome is SendOutcome.FAILED and down.error == "network error (ConnectError)"
    assert settings.TELEGRAM_BOT_TOKEN not in (down.error or "")


async def test_garbage_200_body_is_a_failure_not_a_crash() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>not json</html>")

    async with _client(httpx.MockTransport(handler)) as http:
        assert (await telegram_client.send_message(http, 1, "x")).outcome is SendOutcome.FAILED
