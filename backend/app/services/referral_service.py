"""Referral program: code generation, attribution and reward accrual."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import InvalidReferralCode
from app.models.base import utcnow
from app.models.business import Business
from app.models.invoice import Invoice
from app.models.referral_reward import ReferralReward, RewardStatus, RewardType
from app.services.codes import random_code

REFERRAL_CODE_LENGTH = 8
_MAX_ATTEMPTS = 10


async def generate_unique_referral_code(db: AsyncSession) -> str:
    """Return a random referral code that doesn't exist yet.

    The unique index on ``businesses.referral_code`` remains the final guard against races.
    """
    for _ in range(_MAX_ATTEMPTS):
        code = random_code(REFERRAL_CODE_LENGTH)
        exists = await db.scalar(select(Business.id).where(Business.referral_code == code))
        if exists is None:
            return code
    raise RuntimeError("Could not generate a unique referral code")  # practically unreachable


async def resolve_referrer(db: AsyncSession, referral_code: str | None) -> Business | None:
    """Find the business owning ``referral_code``; ``None`` if no code was supplied.

    Raises:
        InvalidReferralCode: the code was supplied but doesn't exist / owner is inactive.
    """
    if not referral_code:
        return None
    referrer = await db.scalar(select(Business).where(Business.referral_code == referral_code.strip().upper()))
    if referrer is None or not referrer.is_active:
        raise InvalidReferralCode()
    return referrer


async def accrue_referral_reward(db: AsyncSession, invoice: Invoice, paid_at: datetime | None = None) -> ReferralReward | None:
    """Create a PENDING reward for the referrer after the referred business' FIRST paid invoice.

    Idempotent: ``referral_rewards.referred_id`` is unique and we check before inserting.
    Returns the reward, or ``None`` if the business wasn't referred / reward already exists.
    """
    business = await db.get(Business, invoice.business_id)
    if business is None or business.referred_by_id is None:
        return None

    existing = await db.scalar(select(ReferralReward.id).where(ReferralReward.referred_id == business.id))
    if existing is not None:
        return None

    reward = ReferralReward(
        id=uuid.uuid4(),
        referrer_id=business.referred_by_id,
        referred_id=business.id,
        reward_type=RewardType.PERCENTAGE,
        reward_value=settings.REFERRAL_REWARD_PERCENT,
        status=RewardStatus.PENDING,
        created_at=paid_at or utcnow(),
    )
    db.add(reward)
    await db.flush()
    return reward
