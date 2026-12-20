"""Subscription check for the key actions (client creation, campaign sending, CSV export).

The paid tariff and its ``tariff_expires_at`` live on the business, so the check takes a ``Business``.
A paid plan that has expired is inactive. The free tariff has no expiry and stays usable: its quota is
the tariff limit (``TARIFF_CLIENT_LIMITS``), not a subscription, so it must not be blocked here.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import SubscriptionExpired
from app.models.base import utcnow
from app.models.business import Business, Tariff
from app.services.client_service import (
    TARIFF_CLIENT_LIMITS,
    count_active_clients,
    effective_tariff,
)


def check_active_subscription(business: Business, now: datetime | None = None) -> bool:
    """True unless the business has a paid tariff whose period has ended.

    Uses ``effective_tariff``: an expired paid plan falls back to FREE, so the difference between
    "paid" and "expired" is read from the stored tariff, not from the effective one.
    """
    if business.tariff is Tariff.FREE:
        return True
    return effective_tariff(business, now or utcnow()) is not Tariff.FREE


def ensure_active_subscription(business: Business) -> None:
    """Raise :class:`SubscriptionExpired` (403) when the paid subscription has ended."""
    if not check_active_subscription(business):
        raise SubscriptionExpired()


def get_client_limit(tariff: Tariff) -> int:
    """Client quota of a tariff (the limits already in force: ``TARIFF_CLIENT_LIMITS``)."""
    return TARIFF_CLIENT_LIMITS[tariff]


async def check_client_quota(business: Business, db: AsyncSession, now: datetime | None = None) -> bool:
    """True if one more client fits into the business's tariff quota (active clients only)."""
    current = now or utcnow()
    tariff = effective_tariff(business, current)
    active = await count_active_clients(db, business.id, current)
    return active < get_client_limit(tariff)
