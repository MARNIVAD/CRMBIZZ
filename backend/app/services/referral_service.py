"""Referral program: code generation, attribution and reward accrual."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import InvalidReferralCode, ReferralCodeAlreadySet, ReferralCodeTaken
from app.models.base import utcnow
from app.models.business import Business
from app.models.invoice import Invoice
from app.models.referral_reward import ReferralReward, RewardStatus, RewardType


async def claim_referral_code(db: AsyncSession, business: Business, code: str) -> Business:
    """Set the business's own referral code, exactly once.

    ``code`` must already be normalised and validated (see ``ReferralCodeClaim``).

    Raises:
        ReferralCodeAlreadySet: the business already has a code (it can never be changed).
        ReferralCodeTaken: another business uses this code (checked here, and by the unique index
            on ``businesses.referral_code`` for two requests racing each other).
    """
    # Lock the row so two claims of the same business can't both pass the "already set" check.
    locked = await db.scalar(select(Business).where(Business.id == business.id).with_for_update())
    if locked is None:
        raise ReferralCodeAlreadySet()  # business vanished mid-request; treated as "nothing to claim"
    if locked.referral_code:
        raise ReferralCodeAlreadySet()

    taken = await db.scalar(select(Business.id).where(Business.referral_code == code, Business.id != locked.id))
    if taken is not None:
        raise ReferralCodeTaken()

    locked.referral_code = code
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError as exc:
        if "referral_code" in str(exc.orig):
            raise ReferralCodeTaken() from exc
        raise
    return locked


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
