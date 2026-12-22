"""Trigger schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.trigger import TriggerType
from app.services.sanitize import SafeStr


class TriggerCreate(BaseModel):
    """Payload for creating a trigger."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: SafeStr = Field(min_length=1, max_length=100)
    trigger_type: TriggerType
    condition_value: int | None = Field(default=None, ge=0, le=3650)
    message_template: SafeStr = Field(min_length=1, max_length=4000, description="Supports {first_name}")
    is_active: bool = True

    @model_validator(mode="after")
    def _require_condition(self) -> TriggerCreate:
        if self.trigger_type is TriggerType.DAYS_SINCE_VISIT and not self.condition_value:
            raise ValueError("condition_value (days) is required for days_since_visit")
        return self


class TriggerUpdate(BaseModel):
    """Partial update of a trigger."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: SafeStr | None = Field(default=None, min_length=1, max_length=100)
    trigger_type: TriggerType | None = None
    condition_value: int | None = Field(default=None, ge=0, le=3650)
    message_template: SafeStr | None = Field(default=None, min_length=1, max_length=4000)
    is_active: bool | None = None


class TriggerResponse(BaseModel):
    """Trigger as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    name: str
    trigger_type: TriggerType
    condition_value: int | None
    message_template: str
    is_active: bool
    created_at: datetime
