"""Client-base limit of the business: the count of LIVING clients against the chosen step.

Only active clients count (``client_service.active_client_clause``): not archived, not blocked the bot (bounce_count below
MAX_BOUNCES), and touched within the last 90 days. Clients that fall out of this set are never deleted: a client that
has been sleeping for 90+ days stays in the base, it only stops counting toward the limit and is shown as sleeping.

The limit is a warning at 80% (``limit_warning``) and a block at 100%. At 100% a new client who scans the QR code is still
saved; what is blocked is starting a new mass mailing and issuing new promo codes. The user is sent to the tariffs.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ClientLimitReached
from app.core.tariff_grid import BLOCK_SHARE, DEFAULT_CLIENT_LIMIT, WARNING_SHARE
from app.models.base import utcnow
from app.models.client import Client
from app.services.client_service import active_client_clause


@dataclass(frozen=True, slots=True)
class ClientLimitState:
    limit: int
    active: int
    sleeping: int  # not active by the 90-day rule, but still in the base (shown, never deleted)
    limit_warning: bool  # active >= 80% of the limit
    limit_reached: bool  # active >= 100% of the limit: mass mailings and new codes are blocked

    @property
    def share(self) -> Decimal:
        return Decimal(self.active) / Decimal(self.limit) if self.limit else Decimal(1)


def state_for(active: int, sleeping: int, limit: int) -> ClientLimitState:
    """The limit state from the counts. Pure: the thresholds are compared with exact decimals."""
    share = Decimal(active) / Decimal(limit) if limit else Decimal(1)
    return ClientLimitState(
        limit=limit,
        active=active,
        sleeping=sleeping,
        limit_warning=share >= WARNING_SHARE,
        limit_reached=share >= BLOCK_SHARE,
    )


async def count_sleeping_clients(db: AsyncSession, business_id: uuid.UUID, now: datetime | None = None) -> int:
    """Clients that are not archived and not blocked, but have been silent for 90+ days (shown, not counted)."""
    from app.services.client_service import MAX_BOUNCES, ACTIVITY_WINDOW

    current = now or utcnow()
    cutoff = current - ACTIVITY_WINDOW
    total = await db.scalar(
        select(func.count(Client.id)).where(
            Client.business_id == business_id,
            Client.is_archived.is_(False),
            Client.bounce_count < MAX_BOUNCES,
            Client.created_at < cutoff,
            (Client.last_activity_at.is_(None)) | (Client.last_activity_at < cutoff),
        )
    )
    return int(total or 0)


async def client_limit_state(
    db: AsyncSession, business_id: uuid.UUID, limit: int = DEFAULT_CLIENT_LIMIT, now: datetime | None = None
) -> ClientLimitState:
    """The current limit state of a business: live clients against ``limit``."""
    from app.services.client_service import count_active_clients

    current = now or utcnow()
    active = await count_active_clients(db, business_id, current)
    sleeping = await count_sleeping_clients(db, business_id, current)
    return state_for(active, sleeping, limit)


def ensure_can_send_or_issue(state: ClientLimitState) -> None:
    """Raise ClientLimitReached (409) when the limit is reached: no new mass mailing and no new promo codes."""
    if state.limit_reached:
        raise ClientLimitReached(limit=state.limit, active=state.active)
