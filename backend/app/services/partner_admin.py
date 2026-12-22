"""Admin view of the partners: who is a partner, their rate and what they are owed; and the leader flag."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessNotFound
from app.models.business import Business
from app.services import referral_stats
from app.services.referral_commission import partner_rate


async def list_partners(db: AsyncSession) -> list[dict[str, object]]:
    """Every business that has referred someone or holds a referral code (i.e. could act as a partner)."""
    referred_count = (
        select(Business.referred_by_id, func.count(Business.id).label("n"))
        .where(Business.referred_by_id.is_not(None))
        .group_by(Business.referred_by_id)
        .subquery()
    )
    rows = await db.execute(
        select(Business, func.coalesce(referred_count.c.n, 0))
        .outerjoin(referred_count, referred_count.c.referred_by_id == Business.id)
        .where((Business.referral_code.is_not(None)) | (referred_count.c.n.is_not(None)))
        .order_by(Business.name)
    )
    result: list[dict[str, object]] = []
    for business, count in rows.all():
        figures = await referral_stats.referral_figures(db, business.id)
        result.append(
            {
                "business_id": business.id,
                "name": business.name,
                "promo_code": business.referral_code,
                "is_leader": business.is_leader,
                "rate": partner_rate(business.is_leader),
                "referred_count": int(count),
                "pending_payout": float(figures.balance),
            }
        )
    return result


async def set_leader(db: AsyncSession, business_id: uuid.UUID, is_leader: bool) -> Business:
    """Switch a partner between the 20% and the 30% (leader) rate. Only the admin endpoint calls this."""
    business = await db.get(Business, business_id)
    if business is None:
        raise BusinessNotFound()
    business.is_leader = is_leader
    await db.flush()
    return business
