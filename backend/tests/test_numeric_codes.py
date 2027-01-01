"""4-digit codes: PART-XXXX (partner) and KASSA-XXXX (till). Normalisation is pure; the rest needs PostgreSQL.

Collisions: PART-1234 and KASSA-1234 are different codes (the type is part of every key). Writes go to TEST_DATABASE_URL.
"""

from __future__ import annotations

import random
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from app.services.numeric_codes import CodeType, normalize_numeric_code, random_numeric_code
from tests.promo_helpers import API, make_owner, needs_db

# --- pure normalisation (no database) --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1234", "1234"),
        ("  1234  ", "1234"),
        ("12 34", "1234"),
        ("12-34", "1234"),
        ("0042", "0042"),  # leading zeros are part of the code
        ("PART-1234", "1234"),
        ("part-1234", "1234"),
        ("Part 1234", "1234"),
    ],
)
def test_partner_input_normalises_to_four_digits(raw: str, expected: str) -> None:
    assert normalize_numeric_code(raw, CodeType.PARTNER) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("KASSA-1234", "1234"), ("kassa-1234", "1234"), (" kassa 12-34 ", "1234")],
)
def test_kassa_input_normalises_to_four_digits(raw: str, expected: str) -> None:
    assert normalize_numeric_code(raw, CodeType.KASSA) == expected


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "123",  # too short
        "12345",  # too long
        "12a4",  # not digits
        "ABCD",  # letters
        "PART-",  # prefix only
        "PART-12A4",
    ],
)
def test_invalid_input_is_refused(raw: str | None) -> None:
    assert normalize_numeric_code(raw, CodeType.PARTNER) is None
    assert normalize_numeric_code(raw, CodeType.KASSA) is None


def test_wrong_prefix_is_refused_on_each_screen() -> None:
    assert normalize_numeric_code("KASSA-1234", CodeType.PARTNER) is None
    assert normalize_numeric_code("PART-1234", CodeType.KASSA) is None


def test_display_adds_the_prefix_only() -> None:
    assert CodeType.PARTNER.display("1234") == "PART-1234"
    assert CodeType.KASSA.display("1234") == "KASSA-1234"
    # The same digits, two different things: the collision the design has to avoid.
    assert CodeType.PARTNER.display("1234") != CodeType.KASSA.display("1234")


def test_random_code_is_four_digits() -> None:
    for _ in range(200):
        code = random_numeric_code()
        assert len(code) == 4 and code.isdigit()


# --- database (PostgreSQL) ---------------------------------------------------------------------------------------


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()


async def _add_code(business_id: uuid.UUID, code_type: str, code: str) -> None:
    from app.core.database import async_session_factory
    from app.models.business_code import BusinessCode

    async with async_session_factory() as session:
        session.add(BusinessCode(business_id=business_id, code_type=code_type, code=code))
        await session.commit()


async def _business_id(headers: dict[str, str]) -> uuid.UUID:
    from sqlalchemy import select

    from app.core.database import async_session_factory
    from app.models.business import Business

    owner = int(headers["X-Debug-Telegram-Id"])
    async with async_session_factory() as session:
        return uuid.UUID(str(await session.scalar(select(Business.id).where(Business.owner_telegram_id == owner))))


def _four_digits() -> str:
    return f"{random.randint(0, 9999):04d}"


@needs_db
async def test_partner_and_kassa_with_the_same_digits_do_not_collide(http: httpx.AsyncClient) -> None:
    """PART-1234 (partner) and KASSA-1234 (till) can both exist: the type is part of every key."""
    headers = await make_owner(http)
    business_id = await _business_id(headers)
    digits = _four_digits()
    await _add_code(business_id, "partner", digits)
    await _add_code(business_id, "kassa", digits)  # must not raise an integrity error

    resp = await http.post(f"{API}/codes/kassa/redeem", json={"code": digits}, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["display"] == f"KASSA-{digits}"


@needs_db
async def test_kassa_redeem_accepts_spaces_hyphen_prefix_and_case(http: httpx.AsyncClient) -> None:
    headers = await make_owner(http)
    business_id = await _business_id(headers)
    digits = _four_digits()
    await _add_code(business_id, "kassa", digits)
    typed = f" kassa-{digits[:2]} {digits[2:]} "

    resp = await http.post(f"{API}/codes/kassa/redeem", json={"code": typed}, headers=headers)

    assert resp.status_code == 200, resp.text
    assert resp.json()["code"] == digits


@needs_db
async def test_kassa_redeem_is_refused_for_another_business(http: httpx.AsyncClient) -> None:
    owner = await make_owner(http)
    other = await make_owner(http)
    owner_business = await _business_id(owner)
    digits = _four_digits()
    await _add_code(owner_business, "kassa", digits)

    resp = await http.post(f"{API}/codes/kassa/redeem", json={"code": digits}, headers=other)

    assert resp.status_code == 404
    assert resp.json()["code"] == "business_code_not_found"


@needs_db
async def test_kassa_double_redeem_is_refused(http: httpx.AsyncClient) -> None:
    headers = await make_owner(http)
    business_id = await _business_id(headers)
    digits = _four_digits()
    await _add_code(business_id, "kassa", digits)

    first = await http.post(f"{API}/codes/kassa/redeem", json={"code": digits}, headers=headers)
    again = await http.post(f"{API}/codes/kassa/redeem", json={"code": digits}, headers=headers)

    assert first.status_code == 200
    assert again.status_code == 409
    assert again.json()["code"] == "business_code_already_redeemed"


@needs_db
async def test_invalid_kassa_input_is_400_not_500(http: httpx.AsyncClient) -> None:
    headers = await make_owner(http)
    for bad in ("123", "12345", "ABCD", "PART-1234"):
        resp = await http.post(f"{API}/codes/kassa/redeem", json={"code": bad}, headers=headers)
        assert resp.status_code == 400, bad
        assert resp.json()["code"] == "numeric_code_invalid"


@needs_db
async def test_partner_attach_grants_discount_once_and_attaches_partner(http: httpx.AsyncClient) -> None:
    partner_headers = await make_owner(http)
    partner_id = await _business_id(partner_headers)
    digits = _four_digits()
    await _add_code(partner_id, "partner", digits)
    client_headers = await make_owner(http)

    first = await http.post(f"{API}/codes/partner/attach", json={"code": f"PART-{digits}"}, headers=client_headers)
    again = await http.post(f"{API}/codes/partner/attach", json={"code": digits}, headers=client_headers)

    assert first.status_code == 200, first.text
    body = first.json()
    assert body["partner_display"] == f"PART-{digits}"
    assert body["discount_percent"] == 10.0 and body["discount_months"] == 3
    assert again.status_code == 409 and again.json()["code"] == "partner_promo_already_used"


@needs_db
async def test_unknown_partner_code_is_400(http: httpx.AsyncClient) -> None:
    headers = await make_owner(http)
    # A code no business holds: pick one that is not in the database.
    from sqlalchemy import select

    from app.core.database import async_session_factory
    from app.models.business_code import BusinessCode

    async with async_session_factory() as session:
        taken = set(await session.scalars(select(BusinessCode.code).where(BusinessCode.code_type == "partner")))
    free = next(f"{n:04d}" for n in range(10000) if f"{n:04d}" not in taken)

    resp = await http.post(f"{API}/codes/partner/attach", json={"code": free}, headers=headers)
    assert resp.status_code == 400
    assert resp.json()["code"] == "partner_code_not_found"
