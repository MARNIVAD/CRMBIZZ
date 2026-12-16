"""Referral schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.referral_reward import RewardStatus, RewardType


class ReferralRewardCreate(BaseModel):
    """Internal payload for creating a reward."""

    referrer_id: uuid.UUID
    referred_id: uuid.UUID
    reward_type: RewardType
    reward_value: float = Field(gt=0)


class ReferralRewardUpdate(BaseModel):
    """Partial update of a reward."""

    status: RewardStatus | None = None


class ReferralRewardResponse(BaseModel):
    """Reward as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    referrer_id: uuid.UUID
    referred_id: uuid.UUID
    reward_type: RewardType
    reward_value: float
    status: RewardStatus
    paid_at: datetime | None
    created_at: datetime
