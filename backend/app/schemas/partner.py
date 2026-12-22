"""Partner dashboard and admin partner-management schemas."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field


class PartnerStatsOut(BaseModel):
    total_earned: float
    pending_payout: float
    total_referred_clients: int
    my_rate: float


class PartnerTransactionOut(BaseModel):
    invoice_id: uuid.UUID
    client_business_id: uuid.UUID
    client_name: str
    paid_at: str | None
    sale_amount: float
    commission_amount: float


class PartnerTransactionPage(BaseModel):
    items: list[PartnerTransactionOut]
    total: int
    limit: int
    offset: int


class AdminPartnerOut(BaseModel):
    business_id: uuid.UUID
    name: str
    promo_code: str | None
    is_leader: bool
    rate: float
    referred_count: int
    pending_payout: float


class LeaderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_leader: bool = Field(description="True makes the partner a leader (30%), False returns it to 20%")
