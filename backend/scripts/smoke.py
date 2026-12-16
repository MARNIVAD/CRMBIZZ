"""End-to-end smoke test (ASGI, real database). Run from ``backend/``:

    PYTHONPATH=. python scripts/smoke.py

Needs a migrated database (``alembic upgrade head``) reachable via ``DATABASE_URL``.
Uses random Telegram ids, so it can be re-run against the same database.
"""

from __future__ import annotations

import asyncio
import random
import re
import sys
import uuid
from collections.abc import Callable, Iterator

import httpx

from app.core.config import settings
from app.core.database import engine
from app.main import app
from app.services import client_service
from app.services.codes import CODE_ALPHABET

API = "/api/v1"
PROMO_RE = re.compile(rf"^[{CODE_ALPHABET}]{{8}}$")
_failures: list[str] = []


def check(label: str, condition: bool, extra: object = "") -> None:
    """Record and print one assertion."""
    print(f"  [{'OK' if condition else 'FAIL'}] {label} {extra}".rstrip())
    if not condition:
        _failures.append(label)


def owner_headers(telegram_id: int) -> dict[str, str]:
    return {"X-Debug-Telegram-Id": str(telegram_id)}


async def smoke_promo_codes(client: httpx.AsyncClient) -> None:
    print("== Promo codes ==")
    owner = random.randint(10**9, 10**10)
    h = owner_headers(owner)
    r = await client.post(f"{API}/businesses", json={"name": "Promo Cafe"}, headers=h)
    check("business created", r.status_code == 201, r.status_code)

    codes: list[str] = []
    for i in range(30):
        r = await client.post(f"{API}/clients", json={"first_name": f"C{i}", "phone": f"+7900{i:07d}"}, headers=h)
        if r.status_code != 201:
            check(f"client {i} created", False, r.text)
            return
        codes.append(r.json()["promo_code"])
    check("all 30 clients created with promo_code", len(codes) == 30)
    check("every promo_code is 8 chars from the allowed alphabet", all(PROMO_RE.match(c) for c in codes))
    check("promo codes are unique", len(set(codes)) == len(codes))

    r = await client.get(f"{API}/clients?limit=200", headers=h)
    listed = {item["promo_code"] for item in r.json()["items"]}
    check("GET /clients returns promo_code", listed == set(codes))

    r = await client.get(f"{API}/clients?limit=200", headers=h)
    check("every client has source='manual'", {i["source"] for i in r.json()["items"]} == {"manual"})
    r = await client.post(
        f"{API}/clients", json={"first_name": "Spoof", "source": "qr_registration"}, headers=h
    )
    check(
        "source can't be set through POST /clients (always 'manual')",
        r.status_code == 201 and r.json()["source"] == "manual",
        r.json().get("source"),
    )

    r = await client.post(f"{API}/clients", json={"first_name": "Dup", "phone": "+79000000001"}, headers=h)
    check("duplicate phone -> 409", r.status_code == 409, r.status_code)
    r = await client.post(f"{API}/clients", json={"first_name": "After409"}, headers=h)
    check("creating works after a 409", r.status_code == 201, r.status_code)

    # Collision retry: the generator first returns an already used code, then a fresh one.
    taken = codes[0]
    fresh = next(c for c in (client_service.random_code(8) for _ in range(100)) if c not in codes)
    sequence: Iterator[str] = iter([taken, taken, fresh])
    original: Callable[[], str] = client_service.generate_promo_code
    client_service.generate_promo_code = lambda: next(sequence)  # type: ignore[assignment]
    try:
        r = await client.post(f"{API}/clients", json={"first_name": "Collision"}, headers=h)
    finally:
        client_service.generate_promo_code = original  # type: ignore[assignment]
    check("promo_code collision is retried transparently", r.status_code == 201 and r.json()["promo_code"] == fresh, r.status_code)


async def smoke_business_qr_token(client: httpx.AsyncClient) -> None:
    print("== Business qr_token ==")
    tokens: list[str] = []
    for _ in range(3):
        h = owner_headers(random.randint(10**9, 10**10))
        r = await client.post(f"{API}/businesses", json={"name": "QR Shop"}, headers=h)
        body = r.json()
        check("POST /businesses returns qr_token", r.status_code == 201 and bool(body.get("qr_token")), r.status_code)
        me = await client.get(f"{API}/businesses/me", headers=h)
        check("GET /businesses/me returns the same qr_token", me.json().get("qr_token") == body.get("qr_token"))
        tokens.append(body["qr_token"])
    check("qr_token is URL-safe and 43 chars long", all(re.fullmatch(r"[A-Za-z0-9_-]{43}", t) for t in tokens))
    check("business qr_tokens are unique", len(set(tokens)) == len(tokens))

    r = await client.patch(f"{API}/businesses/me", json={"name": "Renamed"}, headers=h)
    check("qr_token is stable after PATCH /businesses/me", r.json().get("qr_token") == tokens[-1], r.status_code)

async def _smoke_qr_race_and_limit(client: httpx.AsyncClient, token: str, tg_race: int) -> None:
    """Parallel scans, tariff limit and deactivated business for POST /qr/register."""
    from sqlalchemy import update

    from app.core.database import async_session_factory
    from app.models.business import Business

    url = f"{API}/qr/register"

    # --- parallel scans of the same person -> exactly one client ---
    results = await asyncio.gather(
        *[client.post(url, json={"qr_token": token, "telegram_id": tg_race, "first_name": "Race"}) for _ in range(8)]
    )
    codes = sorted(r.status_code for r in results)
    check("8 parallel scans: only 201/200 answers", set(codes) <= {200, 201}, codes)
    check("8 parallel scans: exactly one created", codes.count(201) == 1, codes)
    check("8 parallel scans: same client_id everywhere", len({r.json()["client_id"] for r in results}) == 1)

    # --- tariff limit (free = 50) closes NEW registrations only ---
    h2 = owner_headers(random.randint(10**9, 10**10))
    biz2 = (await client.post(f"{API}/businesses", json={"name": "Full Shop"}, headers=h2)).json()
    base = random.randint(10**11, 10**12)
    for i in range(50):
        await client.post(url, json={"qr_token": biz2["qr_token"], "telegram_id": base + i, "first_name": f"N{i}"})
    r = await client.post(url, json={"qr_token": biz2["qr_token"], "telegram_id": base + 999, "first_name": "Late"})
    check("limit reached: new client -> 403, tariff not disclosed", r.status_code == 403 and "free" not in r.text, r.status_code)
    r = await client.post(url, json={"qr_token": biz2["qr_token"], "telegram_id": base, "first_name": "N0-renamed"})
    check("limit reached: existing client can still re-scan", r.status_code == 200 and r.json()["is_new"] is False, r.status_code)

    # --- deactivated business looks like an unknown one ---
    async with async_session_factory() as s:
        await s.execute(update(Business).where(Business.qr_token == biz2["qr_token"]).values(is_active=False))
        await s.commit()
    r = await client.post(url, json={"qr_token": biz2["qr_token"], "telegram_id": base, "first_name": "X"})
    check("deactivated business -> 404", r.status_code == 404, r.status_code)


async def smoke_qr_register(client: httpx.AsyncClient) -> None:
    print("== QR registration ==")
    h = owner_headers(random.randint(10**9, 10**10))
    biz = (await client.post(f"{API}/businesses", json={"name": "QR Bakery"}, headers=h)).json()
    token = biz["qr_token"]
    tg = random.randint(10**10, 10**11)
    url = f"{API}/qr/register"

    # --- 1) new client (public: no auth headers at all) ---
    r = await client.post(url, json={"qr_token": token, "telegram_id": tg, "first_name": "Anna", "last_name": "Ivanova"})
    body = r.json()
    check("new client: 201, is_new=true", r.status_code == 201 and body.get("is_new") is True, r.status_code)
    check("response has business_name", body.get("business_name") == "QR Bakery")
    check("promo_code is present (8 chars)", bool(PROMO_RE.match(body.get("promo_code", ""))), body.get("promo_code"))
    client_id, promo = body["client_id"], body["promo_code"]

    stored = (await client.get(f"{API}/clients/{client_id}", headers=h)).json()
    check("stored client: source='qr_registration'", stored.get("source") == "qr_registration", stored.get("source"))
    check(
        "stored client has the telegram_id and names",
        (stored["telegram_id"], stored["first_name"], stored["last_name"]) == (tg, "Anna", "Ivanova"),
    )
    check("stored promo_code matches the response", stored["promo_code"] == promo)

    # --- 2) same telegram_id again: refresh, no duplicate ---
    await asyncio.sleep(0.05)
    r = await client.post(url, json={"qr_token": token, "telegram_id": tg, "first_name": "Anna-Maria"})
    body2 = r.json()
    check("repeat scan: 200, is_new=false", r.status_code == 200 and body2.get("is_new") is False, r.status_code)
    check("repeat scan: same client_id and promo_code", (body2["client_id"], body2["promo_code"]) == (client_id, promo))
    after = (await client.get(f"{API}/clients/{client_id}", headers=h)).json()
    check("first_name updated", after["first_name"] == "Anna-Maria", after["first_name"])
    check("last_name kept when not sent", after["last_name"] == "Ivanova", after["last_name"])
    check("updated_at moved forward", after["updated_at"] > stored["updated_at"])
    check("source unchanged by a repeat scan", after["source"] == "qr_registration")

    r = await client.post(
        url, json={"qr_token": token, "telegram_id": tg, "first_name": "Anna-Maria", "last_name": "Petrova"}
    )
    after = (await client.get(f"{API}/clients/{client_id}", headers=h)).json()
    check("last_name updated when sent", r.status_code == 200 and after["last_name"] == "Petrova")
    page = (await client.get(f"{API}/clients?limit=200", headers=h)).json()
    check("no duplicate client was created", page["total"] == 1, page["total"])

    # --- 3) errors ---
    r = await client.post(url, json={"qr_token": "no-such-token", "telegram_id": tg, "first_name": "X"})
    check("unknown qr_token -> 404", r.status_code == 404 and r.json()["detail"] == "Business not found", r.status_code)
    r = await client.post(url, json={"qr_token": token, "telegram_id": 0, "first_name": "X"})
    check("invalid telegram_id -> 422", r.status_code == 422, r.status_code)
    r = await client.post(url, json={"qr_token": token, "telegram_id": tg + 1, "first_name": ""})
    check("empty first_name -> 422", r.status_code == 422, r.status_code)

    # --- 4) telegram_id taken by another client of the same business -> 409 ---
    r = await client.post(f"{API}/clients", json={"first_name": "Manual", "telegram_id": tg + 7}, headers=h)
    check("manual client with telegram_id created", r.status_code == 201, r.status_code)
    r = await client.post(f"{API}/clients", json={"first_name": "Manual2", "telegram_id": tg + 7}, headers=h)
    check("duplicate telegram_id via POST /clients -> 409", r.status_code == 409, r.status_code)
    r = await client.post(url, json={"qr_token": token, "telegram_id": tg + 7, "first_name": "Manual-renamed"})
    check("QR scan of an existing manual client updates it", r.status_code == 200 and r.json()["is_new"] is False)
    page = (await client.get(f"{API}/clients?limit=200", headers=h)).json()
    check("still no duplicates", page["total"] == 2, page["total"])

    await _smoke_qr_race_and_limit(client, token, tg + 100)



async def smoke_returns_confirm(client: httpx.AsyncClient) -> None:
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import func, select

    from app.core.database import async_session_factory
    from app.models.return_event import ReturnEvent

    print("== Returns: manual confirmation ==")
    owner_tg = random.randint(10**9, 10**10)
    h = owner_headers(owner_tg)
    await client.post(f"{API}/businesses", json={"name": "Returns Cafe"}, headers=h)
    c1 = (await client.post(f"{API}/clients", json={"first_name": "Olga", "last_name": "Smirnova"}, headers=h)).json()
    c2 = (await client.post(f"{API}/clients", json={"first_name": "Igor"}, headers=h)).json()
    url = f"{API}/returns/confirm"

    # --- happy path ---
    before = datetime.now(timezone.utc) - timedelta(seconds=2)
    r = await client.post(url, json={"client_id": c1["id"], "check_amount": 1250.5}, headers=h)
    body = r.json()
    check("confirm: 201", r.status_code == 201, r.status_code)
    check("confirm: client_name is 'First Last'", body.get("client_name") == "Olga Smirnova", body.get("client_name"))
    check("confirm: check_amount echoed", body.get("check_amount") == 1250.5, body.get("check_amount"))
    returned_at = datetime.fromisoformat(body["returned_at"])
    check("confirm: returned_at is ~now", before <= returned_at <= datetime.now(timezone.utc) + timedelta(seconds=2), body["returned_at"])
    async with async_session_factory() as s:
        ev = await s.scalar(select(ReturnEvent).where(ReturnEvent.id == body["return_event_id"]))
    check("stored: source='manual'", ev is not None and ev.source.value == "manual", ev and ev.source)
    check("stored: confirmed_by_admin = caller telegram_id", ev is not None and ev.confirmed_by_admin == owner_tg, ev and ev.confirmed_by_admin)
    check("stored: right business/client, no promo code", ev is not None and str(ev.client_id) == c1["id"] and ev.promo_code_used is None)

    # --- amount handling ---
    r = await client.post(url, json={"client_id": c1["id"], "check_amount": 0.1 + 0.2}, headers=h)
    check("float artefact 0.30000000000000004 -> 0.3", r.status_code == 201 and r.json()["check_amount"] == 0.3, r.json())
    for label, amount in [("zero", 0), ("negative", -10), ("sub-cent", 0.001), ("above column limit", 1e12)]:
        r = await client.post(url, json={"client_id": c1["id"], "check_amount": amount}, headers=h)
        check(f"check_amount {label} -> 422", r.status_code == 422, r.status_code)
    r = await client.post(url, json={"client_id": c1["id"], "check_amount": "abc"}, headers=h)
    check("check_amount not a number -> 422", r.status_code == 422, r.status_code)

    # --- promo code ---
    r = await client.post(url, json={"client_id": c1["id"], "check_amount": 500, "promo_code": c1["promo_code"].lower()}, headers=h)
    check("own promo_code (any case) accepted", r.status_code == 201, r.status_code)
    async with async_session_factory() as s:
        ev = await s.scalar(select(ReturnEvent).where(ReturnEvent.id == r.json()["return_event_id"]))
    check("promo_code stored upper-case", ev is not None and ev.promo_code_used == c1["promo_code"], ev and ev.promo_code_used)
    r = await client.post(url, json={"client_id": c1["id"], "check_amount": 500, "promo_code": "NOSUCH22"}, headers=h)
    check("unknown promo_code -> 422", r.status_code == 422 and r.json()["code"] == "invalid_promo_code", r.status_code)
    r = await client.post(url, json={"client_id": c1["id"], "check_amount": 500, "promo_code": c2["promo_code"]}, headers=h)
    check("another client's promo_code -> 422", r.status_code == 422, r.status_code)

    # --- tenant isolation ---
    h_other = owner_headers(random.randint(10**9, 10**10))
    await client.post(f"{API}/businesses", json={"name": "Other Shop"}, headers=h_other)
    r = await client.post(url, json={"client_id": c1["id"], "check_amount": 100}, headers=h_other)
    check("someone else's client -> 404", r.status_code == 404, r.status_code)
    r = await client.post(url, json={"client_id": str(uuid.uuid4()), "check_amount": 100}, headers=h)
    check("nonexistent client -> 404 (same answer)", r.status_code == 404, r.status_code)
    other_client = (await client.post(f"{API}/clients", json={"first_name": "Foreign"}, headers=h_other)).json()
    r = await client.post(url, json={"client_id": c1["id"], "check_amount": 100, "promo_code": other_client["promo_code"]}, headers=h)
    check("promo_code of another business -> 422 (same as unknown)", r.status_code == 422, r.status_code)

    # --- roles / auth ---
    r = await client.post(url, json={"client_id": c1["id"], "check_amount": 100})
    check("no auth -> 401", r.status_code == 401, r.status_code)
    r = await client.post(url, json={"client_id": c1["id"], "check_amount": 100}, headers=owner_headers(random.randint(10**9, 10**10)))
    check("unregistered user -> 404", r.status_code == 404, r.status_code)

    # --- nothing was recorded by the failed calls ---
    async with async_session_factory() as s:
        total = await s.scalar(select(func.count(ReturnEvent.id)).where(ReturnEvent.client_id == c1["id"]))
        foreign = await s.scalar(select(func.count(ReturnEvent.id)).where(ReturnEvent.client_id == c2["id"]))
    check("only the 3 valid confirmations were stored for the client", total == 3, total)
    check("failed calls stored nothing for the other client", foreign == 0, foreign)



async def _add_message(business_id: str, client_id: str, days_before: float, status: str = "sent") -> None:
    """Insert a message_logs row sent ``days_before`` days ago (mailing is a stub, so the test fabricates history)."""
    from datetime import datetime, timedelta, timezone

    from app.core.database import async_session_factory
    from app.models.message_log import MessageLog, MessageStatus, SourceType

    async with async_session_factory() as s:
        s.add(
            MessageLog(
                business_id=uuid.UUID(business_id),
                client_id=uuid.UUID(client_id),
                source_type=SourceType.MANUAL,
                status=MessageStatus(status),
                sent_at=datetime.now(timezone.utc) - timedelta(days=days_before),
            )
        )
        await s.commit()


def _csv(rows: list[str], header: str = "date,phone,amount") -> dict[str, tuple[str, bytes, str]]:
    """multipart ``file`` field with a CSV made of ``header`` + ``rows``."""
    return {"file": ("sales.csv", ("\n".join([header, *rows]) + "\n").encode(), "text/csv")}


DUP_REASON = "duplicate (same client, day and amount already recorded)"
NO_MSG_REASON = "no message in the 30 days before the sale"


async def smoke_sales_csv(client: httpx.AsyncClient) -> None:
    from datetime import date, timedelta

    from sqlalchemy import func, select

    from app.core.database import async_session_factory
    from app.models.return_event import ReturnEvent

    print("== Sales CSV upload ==")
    h = owner_headers(random.randint(10**9, 10**10))
    biz = (await client.post(f"{API}/businesses", json={"name": "CSV Cafe"}, headers=h)).json()
    url = f"{API}/clients/upload-sales-csv"
    today = date.today()

    def d(n: int) -> str:
        return (today - timedelta(days=n)).isoformat()

    async def new_client(name: str, phone: str) -> str:
        return (await client.post(f"{API}/clients", json={"first_name": name, "phone": phone}, headers=h)).json()["id"]

    ann = await new_client("Ann", "+7 (900) 111-22-33")  # recent message -> attributable
    bob = await new_client("Bob", "+79002223344")  # message 45 days ago -> outside the window
    await new_client("Cat", "+79003334455")  # no messages at all
    dan = await new_client("Dan", "+79004445566")  # only failed/blocked/pending messages
    eve = await new_client("Eve", "+79005556677")  # message AFTER the sale
    await new_client("Twin1", "+79007778899")  # stored strings differ ("+7..." vs "7..."), so the
    await new_client("Twin2", "79007778899")  # unique(business_id, phone) allows both, yet digits are equal
    for cid, days, status in [(ann, 3, "delivered"), (bob, 45, "sent"), (dan, 3, "failed"), (dan, 3, "blocked"), (dan, 3, "pending")]:
        await _add_message(biz["id"], cid, days, status)
    await _add_message(biz["id"], eve, 1, "sent")

    rows = [
        f"{d(1)},+7 (900) 111-22-33,1500.50",  # line 2: matched (format differs from the stored one)
        f"{d(2)},79001112233,800",  # line 3: matched, another day
        f'{d(1)},7 900 111 22 33,"1 500,50"',  # line 4: duplicate of line 2 (quoted decimal comma)
        f"{d(1)},79002223344,300",  # line 5: Bob, message too old
        f"{d(1)},79003334455,300",  # line 6: Cat, no messages
        f"{d(1)},79004445566,300",  # line 7: Dan, messages never delivered
        f"{d(5)},79005556677,300",  # line 8: Eve, message came after the sale
        f"{d(1)},79990000000,300",  # line 9: unknown phone
        f"{d(1)},79007778899,300",  # line 10: ambiguous phone
        f"{(today + timedelta(days=3)).isoformat()},79001112233,300",  # line 11: future date
    ]
    r = await client.post(url, files=_csv(rows), headers=h)
    body = r.json()
    check("valid CSV: 200", r.status_code == 200, r.status_code)
    check("processed counts every data row", body.get("processed") == 10, body.get("processed"))
    check("matched = 2 (Ann on two days)", body.get("matched") == 2, body.get("matched"))
    check("skipped = 8 and processed == matched + skipped", body.get("skipped") == 8 and body["processed"] == body["matched"] + body["skipped"], body.get("skipped"))
    check("total_revenue = 1500.50 + 800", body.get("total_revenue") == 2300.5, body.get("total_revenue"))
    reasons = body.get("skipped_reasons", {})
    check("duplicate inside the file -> skipped", reasons.get(DUP_REASON) == 1, reasons)
    check("old/missing/undelivered/late messages -> 'no message' x4", reasons.get(NO_MSG_REASON) == 4, reasons)
    check("unknown phone reported", reasons.get("client not found") == 1, reasons)
    check("ambiguous phone reported", reasons.get("several clients share this phone") == 1, reasons)
    check("future date -> skipped", reasons.get("date is in the future") == 1, reasons)
    check("issues carry the file line numbers", sorted(i["line"] for i in body["issues"]) == [4, 5, 6, 7, 8, 9, 10, 11], sorted(i["line"] for i in body["issues"]))

    async with async_session_factory() as s:
        events = list(await s.scalars(select(ReturnEvent).where(ReturnEvent.business_id == uuid.UUID(biz["id"]))))
    check("2 ReturnEvents stored, source='csv_upload'", len(events) == 2 and all(e.source.value == "csv_upload" for e in events), len(events))
    check("returned_at = the CSV date, not the upload time", sorted(e.returned_at.date().isoformat() for e in events) == sorted([d(1), d(2)]), [str(e.returned_at) for e in events])
    check("message_log_id linked and uploader recorded", all(e.message_log_id and e.confirmed_by_admin for e in events))

    # --- re-upload of the same file: nothing new is created ---
    r = await client.post(url, files=_csv(rows), headers=h)
    body2 = r.json()
    check("re-upload: matched=0, revenue 0 (idempotent)", r.status_code == 200 and body2["matched"] == 0 and body2["total_revenue"] == 0, body2.get("matched"))
    check("re-upload: earlier matches + in-file duplicate all 'duplicate'", body2["skipped_reasons"].get(DUP_REASON) == 3, body2["skipped_reasons"])
    async with async_session_factory() as s:
        total = await s.scalar(select(func.count(ReturnEvent.id)).where(ReturnEvent.business_id == uuid.UUID(biz["id"])))
    check("re-upload created no rows", total == 2, total)

    # --- a manual confirmation of the same sale also blocks the CSV row ---
    await client.post(f"{API}/returns/confirm", json={"client_id": ann, "check_amount": 42}, headers=h)
    r = await client.post(url, files=_csv([f"{today.isoformat()},79001112233,42"]), headers=h)
    check("CSV row equal to a manual confirmation of that day -> duplicate", r.json()["matched"] == 0 and r.json()["skipped_reasons"].get(DUP_REASON) == 1, r.json())

    await _smoke_sales_csv_bad_input(client, h, ann)




async def _smoke_sales_csv_bad_input(client: httpx.AsyncClient, h: dict[str, str], ann: str) -> None:
    """Broken rows are skipped and the import goes on; broken files are rejected as a whole."""
    from datetime import date, timedelta

    url = f"{API}/clients/upload-sales-csv"
    today = date.today()
    # Ann's message was sent 3 days ago: a sale on that day (or later) is attributable to it.
    good_day = (today - timedelta(days=3)).isoformat()

    # --- broken rows between two good ones: the import continues ---
    rows = [
        f"{good_day},79001112233,100",  # line 2: good
        "not-a-date,79001112233,100",  # line 3: bad date
        f"{good_day},,100",  # line 4: empty phone
        f"{good_day},abc,100",  # line 5: phone is not a number
        f"{good_day},79001112233,abc",  # line 6: amount is not a number
        f"{good_day},79001112233,-50",  # line 7: negative amount
        f"{good_day},79001112233,0",  # line 8: zero amount
        f"{good_day},79001112233,1e99",  # line 9: amount does not fit the column
        f"{good_day},79001112233",  # line 10: missing column
        f"{good_day},79001112233,5,extra",  # line 11: extra column
        "",  # blank lines are ignored, not counted
        f'{good_day},"79001112233,200',  # line 13: unterminated quote swallows the rest of the file
    ]
    r = await client.post(url, files=_csv(rows), headers=h)
    body = r.json()
    check("broken rows: whole request still 200", r.status_code == 200, r.status_code)
    check("broken rows: the good row before them was imported", body.get("matched") == 1 and body.get("total_revenue") == 100.0, body)
    check("broken rows: all others skipped, nothing crashed", body.get("skipped") == body.get("processed", 0) - 1 and body.get("skipped", 0) >= 8, body.get("skipped_reasons"))
    reasons = body.get("skipped_reasons", {})
    check("bad date / phone / amount / column count reported separately", all(k in reasons for k in ("invalid date (expected YYYY-MM-DD)", "invalid phone", "invalid amount", "wrong number of columns")), reasons)

    r = await client.post(url, files=_csv([f"{good_day},79001112233,77", "garbage", f"{(today - timedelta(days=2)).isoformat()},79001112233,88"]), headers=h)
    check("good rows around a bad one are both imported", r.json().get("matched") == 2 and r.json().get("skipped") == 1, r.json())

    # --- file-level problems are rejected before anything is written ---
    r = await client.post(url, files={"file": ("x.csv", b"", "text/csv")}, headers=h)
    check("empty file -> 422", r.status_code == 422 and r.json()["code"] == "invalid_csv_file", r.status_code)
    r = await client.post(url, files=_csv([f"{good_day},79001112233,5"], header="date,phone"), headers=h)
    check("missing header column -> 422", r.status_code == 422, r.status_code)
    r = await client.post(url, files=_csv([f"{good_day},79001112233,5"], header="a,b,c"), headers=h)
    check("wrong header -> 422", r.status_code == 422, r.status_code)
    r = await client.post(url, files={"file": ("x.csv", "date,phone,amount\n2026-01-01,1,1\n".encode("utf-16"), "text/csv")}, headers=h)
    check("non-UTF-8 file -> 422", r.status_code == 422, r.status_code)
    r = await client.post(url, files={"file": ("x.csv", "\ufeffdate,phone,amount\n".encode() + f"{good_day},79001112233,66\n".encode(), "text/csv")}, headers=h)
    check("UTF-8 BOM (Excel) is accepted", r.status_code == 200 and r.json()["matched"] == 1, r.status_code)
    r = await client.post(url, files={"file": ("x.csv", b"date,phone,amount\n" + b"x" * (5 * 1024 * 1024 + 10), "text/csv")}, headers=h)
    check("file over 5 MB -> 413", r.status_code == 413, r.status_code)
    r = await client.post(url, files=_csv([f"{good_day},79001112233,5"] * 5001), headers=h)
    check("more than 5000 rows -> 422, nothing imported", r.status_code == 422, r.status_code)
    r = await client.post(url, headers=h)
    check("no file field -> 422", r.status_code == 422, r.status_code)

    # --- access ---
    r = await client.post(url, files=_csv([f"{good_day},79001112233,5"]))
    check("no auth -> 401", r.status_code == 401, r.status_code)
    other = owner_headers(random.randint(10**9, 10**10))
    await client.post(f"{API}/businesses", json={"name": "Other CSV Shop"}, headers=other)
    r = await client.post(url, files=_csv([f"{(today - timedelta(days=8)).isoformat()},79001112233,999"]), headers=other)
    check("another business can't match this business's clients", r.status_code == 200 and r.json()["matched"] == 0 and r.json()["skipped_reasons"].get("client not found") == 1, r.json())



async def _add_return(business_id: str, client_id: str, amount: float, days_ago: float, source: str) -> None:
    """Insert a ReturnEvent whose ``returned_at`` is ``days_ago`` days in the past (negative = future)."""
    from datetime import datetime, timedelta, timezone
    from decimal import Decimal

    from app.core.database import async_session_factory
    from app.models.return_event import ReturnEvent, ReturnSource

    async with async_session_factory() as s:
        s.add(
            ReturnEvent(
                business_id=uuid.UUID(business_id),
                client_id=uuid.UUID(client_id),
                check_amount=Decimal(str(amount)),
                source=ReturnSource(source),
                returned_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
            )
        )
        await s.commit()


async def _set_plan(business_id: str, tariff: str, expires_in_days: float, paid_currency: str | None = None) -> None:
    """Put a business on ``tariff`` (expiring in ``expires_in_days``) and optionally add a paid invoice."""
    from datetime import datetime, timedelta, timezone
    from decimal import Decimal

    from sqlalchemy import update

    from app.core.database import async_session_factory
    from app.models.business import Business, Tariff
    from app.models.invoice import Invoice, InvoiceStatus

    now = datetime.now(timezone.utc)
    async with async_session_factory() as s:
        await s.execute(
            update(Business)
            .where(Business.id == uuid.UUID(business_id))
            .values(tariff=Tariff(tariff), tariff_expires_at=now + timedelta(days=expires_in_days))
        )
        if paid_currency:
            s.add(
                Invoice(
                    business_id=uuid.UUID(business_id),
                    provider="bank_transfer_vietnam",
                    tariff=tariff,
                    amount=Decimal("1"),
                    currency=paid_currency,
                    status=InvoiceStatus.PAID,
                    paid_at=now,
                )
            )
        await s.commit()



async def _smoke_stats_roi(client: httpx.AsyncClient, h: dict[str, str], biz_id: str) -> None:
    """ROI maths on paid tariffs, currency choice, expired plans, validation and access."""
    url = f"{API}/returns/stats"

    # --- ROI on a paid tariff: cost = 30-day price pro-rated to the period (data: 600 in 30d, 400 in 7d) ---
    await _set_plan(biz_id, "start", 20)
    b30 = (await client.get(url, params={"period": "30d"}, headers=h)).json()
    check("start/RUB: tariff, currency, 30d cost (990)", (b30["tariff"], b30["currency"], b30["subscription_cost"]) == ("start", "RUB", 990.0), b30)
    check("start/RUB: roi 30d = 600 / 990 = 0.61", b30["roi"] == 0.61, b30["roi"])
    b7 = (await client.get(url, params={"period": "7d"}, headers=h)).json()
    check("start/RUB: 7d cost is pro-rated (990*7/30 = 231)", b7["subscription_cost"] == 231.0, b7["subscription_cost"])
    check("start/RUB: roi 7d = 400 / 231 = 1.73", b7["roi"] == 1.73, b7["roi"])

    # --- currency follows the latest paid invoice ---
    await _set_plan(biz_id, "start", 20, paid_currency="VND")
    bv = (await client.get(url, params={"period": "30d"}, headers=h)).json()
    check("paid in VND: currency and cost switch to VND (250000)", (bv["currency"], bv["subscription_cost"]) == ("VND", 250000.0), bv)

    # --- an expired paid plan counts as free ---
    await _set_plan(biz_id, "business", -1)
    be = (await client.get(url, headers=h)).json()
    check("expired paid plan -> tariff 'free', cost 0, roi null", (be["tariff"], be["subscription_cost"], be["roi"]) == ("free", 0.0, None), be)

    # --- empty period on a paid tariff: roi is a real 0, not null ---
    h3 = owner_headers(random.randint(10**9, 10**10))
    biz3 = (await client.post(f"{API}/businesses", json={"name": "Paid Empty"}, headers=h3)).json()
    await _set_plan(biz3["id"], "start", 20)
    b = (await client.get(url, headers=h3)).json()
    check("empty period + paid tariff: zeros and roi = 0.0", (b["total_returns"], b["total_revenue"], b["avg_check"], b["roi"]) == (0, 0.0, 0.0, 0.0), b)

    # --- validation and access ---
    for bad in ["14d", "30", "0d", "", "abc"]:
        r = await client.get(url, params={"period": bad}, headers=h)
        check(f"period={bad!r} -> 422", r.status_code == 422, r.status_code)
    check("no auth -> 401", (await client.get(url)).status_code == 401)
    r = await client.get(url, headers=owner_headers(random.randint(10**9, 10**10)))
    check("user without a business -> 404", r.status_code == 404, r.status_code)
    if settings.TELEGRAM_ADMIN_ID:
        r = await client.get(url, headers=owner_headers(settings.TELEGRAM_ADMIN_ID))
        check("admin role is not a business owner -> 403", r.status_code == 403, r.status_code)



async def smoke_returns_stats(client: httpx.AsyncClient) -> None:
    print("== Returns: ROI stats ==")
    h = owner_headers(random.randint(10**9, 10**10))
    biz = (await client.post(f"{API}/businesses", json={"name": "Stats Cafe"}, headers=h)).json()
    cid = (await client.post(f"{API}/clients", json={"first_name": "Stat"}, headers=h)).json()["id"]
    url = f"{API}/returns/stats"

    # --- empty business: zeros; the free tariff has no cost, so ROI is undefined (null) ---
    r = await client.get(url, headers=h)
    body = r.json()
    zeros = (body["total_returns"], body["total_revenue"], body["avg_check"])
    check("empty: 200 with all-zero numbers", r.status_code == 200 and zeros == (0, 0.0, 0.0), body)
    check("empty: returns_by_source has both keys at 0", body["returns_by_source"] == {"manual": 0, "csv_upload": 0}, body["returns_by_source"])
    check("empty + free tariff: roi is null (cost 0)", body["roi"] is None and body["subscription_cost"] == 0 and body["tariff"] == "free", body)
    check("default period is 30d", body["period"] == "30d")

    # --- known data; another business' data must not leak in ---
    other = owner_headers(random.randint(10**9, 10**10))
    obiz = (await client.post(f"{API}/businesses", json={"name": "Other Stats"}, headers=other)).json()
    ocid = (await client.post(f"{API}/clients", json={"first_name": "Foreign"}, headers=other)).json()["id"]
    await _add_return(obiz["id"], ocid, 9999, 1, "manual")
    known = [(100, 1, "manual"), (300, 5, "manual"), (200, 20, "csv_upload"), (400, 60, "csv_upload"), (1000, 100, "csv_upload"), (777, -2, "manual")]
    for amount, days_ago, source in known:
        await _add_return(biz["id"], cid, amount, days_ago, source)

    body = (await client.get(url, params={"period": "30d"}, headers=h)).json()
    check("30d: total_returns = 3 (60d/100d-old and future ones excluded)", body["total_returns"] == 3, body["total_returns"])
    check("30d: total_revenue = 600", body["total_revenue"] == 600.0, body["total_revenue"])
    check("30d: avg_check = 200", body["avg_check"] == 200.0, body["avg_check"])
    check("30d: returns_by_source = manual 2, csv_upload 1", body["returns_by_source"] == {"manual": 2, "csv_upload": 1}, body["returns_by_source"])
    body7 = (await client.get(url, params={"period": "7d"}, headers=h)).json()
    check("7d: 2 returns, 400 revenue, avg 200", (body7["total_returns"], body7["total_revenue"], body7["avg_check"]) == (2, 400.0, 200.0), body7)
    check("7d: only manual returns", body7["returns_by_source"] == {"manual": 2, "csv_upload": 0}, body7["returns_by_source"])
    body90 = (await client.get(url, params={"period": "90d"}, headers=h)).json()
    check("90d: 4 returns, 1000 revenue, avg 250", (body90["total_returns"], body90["total_revenue"], body90["avg_check"]) == (4, 1000.0, 250.0), body90)
    check("period window is reported", body90["period"] == "90d" and body90["period_start"] < body90["period_end"])

    await _smoke_stats_roi(client, h, biz["id"])




async def main() -> int:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://smoke") as client:
        r = await client.get("/health")
        check("health", r.status_code == 200 and r.json()["database"] == "ok")
        await smoke_promo_codes(client)
        await smoke_business_qr_token(client)
        await smoke_qr_register(client)
        await smoke_returns_confirm(client)
        await smoke_sales_csv(client)
        await smoke_returns_stats(client)
    await engine.dispose()
    print(f"\n{'FAILED: ' + ', '.join(_failures) if _failures else 'ALL CHECKS PASSED'}")
    return 1 if _failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
