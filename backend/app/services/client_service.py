"""Client business logic, including tariff limits."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BusinessLimitExceeded,
    BusinessNotFound,
    ClientAlreadyExists,
    ClientNotFound,
)
from app.models.base import utcnow
from app.models.business import Business, Tariff
from app.models.client import Client, ClientSource
from app.schemas.client import ClientCreate, ClientUpdate
from app.core.tariff_grid import DEFAULT_CLIENT_LIMIT, step_for_limit
from app.services.codes import random_code

PROMO_CODE_LENGTH = 8
_MAX_CODE_ATTEMPTS = 5

# A client counts as recently active if it was created or had an interaction within this many days.
ACTIVITY_WINDOW = timedelta(days=90)
# From this many undeliverable messages on, a client no longer counts as active.
MAX_BOUNCES = 3

# Client limit per stored tariff, taken from the single source of truth (tariff_grid). Keys are the stored enum values,
# so existing businesses keep working without a migration:
#   FREE and START -> the first step (200), BUSINESS -> the 2500 step (what the old BUSINESS plan was priced at).
TARIFF_CLIENT_LIMITS: dict[Tariff, int] = {
    Tariff.FREE: DEFAULT_CLIENT_LIMIT,
    Tariff.START: step_for_limit(200).limit,
    Tariff.BUSINESS: step_for_limit(2500).limit,
}


def effective_tariff(business: Business, now: datetime | None = None) -> Tariff:
    """Tariff in force right now: an expired paid plan falls back to FREE."""
    if (
        business.tariff is not Tariff.FREE
        and business.tariff_expires_at is not None
        and business.tariff_expires_at <= (now or utcnow())
    ):
        return Tariff.FREE
    return business.tariff


def generate_qr_token() -> str:
    """URL-safe random token (43 chars) embedded in the client's QR code."""
    return secrets.token_urlsafe(32)


def generate_promo_code() -> str:
    """Random 8-character promo code (alphabet without look-alike characters, see ``codes.py``)."""
    return random_code(PROMO_CODE_LENGTH)


def _is_generated_code_collision(exc: IntegrityError) -> bool:
    """True if the unique violation is on a generated code (promo_code / qr_token), not on user data."""
    message = str(exc.orig)
    return "promo_code" in message or "qr_token" in message


async def insert_client(
    db: AsyncSession,
    business_id: uuid.UUID,
    values: dict[str, Any],
    *,
    source: str = ClientSource.MANUAL.value,
) -> Client:
    """Insert a client with freshly generated ``qr_token`` and ``promo_code``.

    ``source`` records how the client arrived (see :class:`ClientSource`); it is set by the
    calling flow, never taken from user input.

    Runs in a SAVEPOINT so a failed insert doesn't poison the caller's transaction (or drop its
    row locks). ``promo_code`` is unique across the whole platform: on a (very unlikely)
    collision a new code is generated and the insert retried.

    Raises:
        ClientAlreadyExists: the (business_id, phone) pair is already taken.
    """
    for _ in range(_MAX_CODE_ATTEMPTS):
        client = Client(
            business_id=business_id,
            qr_token=generate_qr_token(),
            promo_code=generate_promo_code(),
            source=source,
            **values,
        )
        try:
            async with db.begin_nested():
                db.add(client)
                await db.flush()
        except IntegrityError as exc:
            if _is_generated_code_collision(exc):
                continue
            if "telegram_id" in str(exc.orig):
                raise ClientAlreadyExists("Client with this telegram_id already exists") from exc
            raise ClientAlreadyExists() from exc
        return client
    raise RuntimeError("Could not generate a unique promo code")  # practically unreachable


async def count_clients(db: AsyncSession, business_id: uuid.UUID) -> int:
    """Number of clients of a business."""
    return int(await db.scalar(select(func.count(Client.id)).where(Client.business_id == business_id)) or 0)


def active_client_clause(now: datetime) -> ColumnElement[bool]:
    """SQL condition of an active client: recent (created or touched within the window), not archived, few bounces.

    The two recency conditions are joined with OR; archiving and bounces exclude the client on top (AND).
    """
    window_start = now - ACTIVITY_WINDOW
    recent = (Client.created_at >= window_start) | (Client.last_activity_at >= window_start)
    return recent & (Client.is_archived.is_(False)) & (Client.bounce_count < MAX_BOUNCES)


async def count_active_clients(db: AsyncSession, business_id: uuid.UUID, now: datetime | None = None) -> int:
    """Clients of a business that count toward the tariff quota."""
    total = await db.scalar(
        select(func.count(Client.id)).where(
            Client.business_id == business_id, active_client_clause(now or utcnow())
        )
    )
    return int(total or 0)


async def list_clients(db: AsyncSession, business_id: uuid.UUID, *, limit: int, offset: int) -> tuple[list[Client], int]:
    """Page of clients (newest first) plus the total count."""
    total = await count_clients(db, business_id)
    rows = await db.scalars(
        select(Client)
        .where(Client.business_id == business_id)
        .order_by(Client.created_at.desc(), Client.id)
        .limit(limit)
        .offset(offset)
    )
    return list(rows), total


async def get_client(db: AsyncSession, business_id: uuid.UUID, client_id: uuid.UUID) -> Client:
    """Fetch a client scoped to the tenant; 404 if it belongs to someone else."""
    client = await db.scalar(select(Client).where(Client.id == client_id, Client.business_id == business_id))
    if client is None:
        raise ClientNotFound()
    return client


async def create_client(db: AsyncSession, business_id: uuid.UUID, data: ClientCreate) -> Client:
    """Create a client after enforcing the tariff limit.

    The business row is locked (``FOR UPDATE``) so concurrent requests can't both pass the
    limit check.

    Raises:
        BusinessLimitExceeded: the tariff's client quota is exhausted.
        ClientAlreadyExists: phone already used inside this business.
    """
    business = await db.scalar(select(Business).where(Business.id == business_id).with_for_update())
    if business is None:
        raise BusinessNotFound()

    # One client-base rule for the whole product: the grid's default limit (see client_limit / tariff_grid).
    limit = DEFAULT_CLIENT_LIMIT
    if await count_active_clients(db, business_id) >= limit:
        raise BusinessLimitExceeded(effective_tariff(business).value, limit)

    return await insert_client(db, business_id, data.model_dump())


async def update_client(db: AsyncSession, business_id: uuid.UUID, client_id: uuid.UUID, data: ClientUpdate) -> Client:
    """Apply a partial update."""
    client = await get_client(db, business_id, client_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(client, field, value)
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError as exc:
        raise ClientAlreadyExists() from exc
    return client


async def _find_by_telegram_id(db: AsyncSession, business_id: uuid.UUID, telegram_id: int) -> Client | None:
    return await db.scalar(
        select(Client).where(Client.business_id == business_id, Client.telegram_id == telegram_id)
    )


def _refresh_profile(client: Client, first_name: str, last_name: str | None) -> None:
    """Apply the name sent by the customer. ``updated_at`` is set explicitly: SQLAlchemy's
    ``onupdate`` doesn't fire when the values are identical (no UPDATE is emitted)."""
    client.first_name = first_name
    if last_name is not None:
        client.last_name = last_name
    client.updated_at = utcnow()


async def register_via_qr(
    db: AsyncSession,
    qr_token: str,
    *,
    telegram_id: int,
    first_name: str,
    last_name: str | None,
) -> tuple[Client, Business, bool]:
    """Register (or refresh) a customer who scanned a business QR code. Public flow.

    Returns ``(client, business, is_new)``. Raises:
        BusinessNotFound: unknown token or deactivated business (same answer: nothing is leaked).
        ClientAlreadyExists: see ``register_telegram_client``.
    """
    business = await db.scalar(select(Business).where(Business.qr_token == qr_token))
    if business is None or not business.is_active:
        raise BusinessNotFound()
    client, is_new = await register_telegram_client(
        db, business, telegram_id=telegram_id, first_name=first_name, last_name=last_name
    )
    return client, business, is_new


async def register_telegram_client(
    db: AsyncSession,
    business: Business,
    *,
    telegram_id: int,
    first_name: str,
    last_name: str | None,
) -> tuple[Client, bool]:
    """Find or create the client of ``business`` for a Telegram account. Shared by the QR flow and the bot.

    Clients are deduplicated by ``(business_id, telegram_id)``; a new one gets ``source='qr_registration'``
    and its own ``promo_code``. An existing one only has its name and ``updated_at`` refreshed (allowed even
    when the tariff limit is reached: nobody new is added).

    Concurrency: creation takes a row lock on the business and re-checks under it, so parallel requests by
    the same person produce exactly one client (the partial unique index on ``(business_id, telegram_id)``
    is the final guard).

    Returns ``(client, is_new)``.

    Raises:
        ClientAlreadyExists: telegram_id taken by another client of this business (409).
    """
    client = await _find_by_telegram_id(db, business.id, telegram_id)
    if client is not None:
        _refresh_profile(client, first_name, last_name)
        await db.flush()
        return client, False

    # Serialise creations per business, then look again: a concurrent request may have won.
    await db.execute(select(Business.id).where(Business.id == business.id).with_for_update())
    client = await _find_by_telegram_id(db, business.id, telegram_id)
    if client is not None:
        _refresh_profile(client, first_name, last_name)
        await db.flush()
        return client, False

    # At the client limit the new client is still saved: only mass mailings and new promo codes are blocked
    # (see client_limit). The owner is pointed to the tariffs from there, not from the QR screen.
    client = await insert_client(
        db,
        business.id,
        {"telegram_id": telegram_id, "first_name": first_name, "last_name": last_name},
        source=ClientSource.QR_REGISTRATION.value,
    )
    return client, True


async def delete_client(db: AsyncSession, business_id: uuid.UUID, client_id: uuid.UUID) -> None:
    """Delete a client."""
    client = await get_client(db, business_id, client_id)
    await db.delete(client)
    await db.flush()
