"""Schemas of the platform-admin panel: overview, resellers, payouts (all under /admin)."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class AdminOverview(BaseModel):
    """Platform totals. ``total_revenue`` is the sum of paid invoices; ``pending_payouts`` is the sum of
    reseller balances that the admin has not paid out yet."""

    total_businesses: int
    total_resellers: int
    total_revenue: float
    pending_payouts: float


class ResellerRow(BaseModel):
    """One reseller: a business that has claimed a referral code."""

    telegram_id: int
    business_name: str
    referral_code: str
    registrations: int
    paid_subscriptions: int
    balance: float


class PayoutCreate(BaseModel):
    """Body of POST /admin/resellers/{telegram_id}/payout."""

    amount: float = Field(gt=0, le=10_000_000)


class PayoutResult(BaseModel):
    success: bool
    new_balance: float


class PayoutResponse(BaseModel):
    """One payout request, as listed in the admin panel."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    amount: Decimal
    status: str
    created_at: datetime
    approved_at: datetime | None


class SubscriptionStatus(str, enum.Enum):
    """Subscription state from the business' tariff and its expiry (the same rule as ``effective_tariff``)."""

    ACTIVE = "active"  # a paid tariff that has not expired yet
    EXPIRED = "expired"  # paid before, the paid period has ended
    NONE = "none"  # never paid


class AdminBusiness(BaseModel):
    """One business in the admin analytics list (GET /admin/businesses)."""

    id: uuid.UUID
    telegram_id: int
    name: str
    created_at: datetime
    subscription_status: SubscriptionStatus
    subscription_months: int
    last_payment_date: datetime | None
    total_paid: float
    is_reseller: bool
