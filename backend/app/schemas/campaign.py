"""Campaign schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.campaign import CampaignStatus
from app.services.sanitize import SafeStr


class CampaignCreate(BaseModel):
    """Payload for creating a campaign."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: SafeStr = Field(min_length=1, max_length=100)
    segment_filter: dict[str, Any] = Field(
        default_factory=dict, examples=[{"status": "active", "days_since_visit": ">30"}]
    )
    message_text: SafeStr = Field(min_length=1, max_length=4000)
    scheduled_at: datetime | None = None


class CampaignUpdate(BaseModel):
    """Partial update of a campaign (only drafts/scheduled are editable)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: SafeStr | None = Field(default=None, min_length=1, max_length=100)
    segment_filter: dict[str, Any] | None = None
    message_text: SafeStr | None = Field(default=None, min_length=1, max_length=4000)
    scheduled_at: datetime | None = None


class CampaignResponse(BaseModel):
    """Campaign as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    name: str
    segment_filter: dict[str, Any]
    message_text: str
    status: CampaignStatus
    scheduled_at: datetime | None
    sent_count: int
    delivered_count: int
    created_at: datetime


class CampaignSendResponse(BaseModel):
    """Answer of ``POST /campaigns/{id}/send``: the campaign is now being delivered in the background."""

    status: str
    campaign_id: uuid.UUID
