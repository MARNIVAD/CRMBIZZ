"""Schemas of the return-tracking endpoints."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_CENT = Decimal("0.01")
MAX_CHECK_AMOUNT = 99_999_999.99  # Numeric(10, 2)


class ReturnConfirmRequest(BaseModel):
    """Manual confirmation: "this client came back and paid ``check_amount``"."""

    model_config = ConfigDict(str_strip_whitespace=True)

    client_id: uuid.UUID
    check_amount: float = Field(gt=0, le=MAX_CHECK_AMOUNT, allow_inf_nan=False)
    promo_code: str | None = Field(default=None, max_length=20, description="Promo code shown by the client")

    @field_validator("check_amount")
    @classmethod
    def _round_to_cents(cls, value: float) -> float:
        """Round half-up to 2 places via Decimal (no binary-float artefacts); reject sub-cent amounts."""
        rounded = Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)
        if rounded <= 0:
            raise ValueError("check_amount must be at least 0.01")
        return float(rounded)

    @field_validator("promo_code")
    @classmethod
    def _normalise_promo_code(cls, value: str | None) -> str | None:
        """Codes are stored upper-case; a blank value means "no promo code"."""
        return (value.upper() or None) if value else None


class ReturnConfirmResponse(BaseModel):
    """The recorded return."""

    model_config = ConfigDict(from_attributes=True)

    return_event_id: uuid.UUID
    client_name: str
    check_amount: float
    returned_at: datetime


class StatsPeriod(str, enum.Enum):
    """Allowed ``period`` values of ``GET /returns/stats``."""

    D7 = "7d"
    D30 = "30d"
    D90 = "90d"

    @property
    def days(self) -> int:
        """Length of the period in days."""
        return int(self.value[:-1])


class ReturnsBySource(BaseModel):
    """Number of returns per way of recording (always both keys, 0 when none)."""

    manual: int = 0
    csv_upload: int = 0


class ReturnStatsResponse(BaseModel):
    """ROI statistics of a business for one period.

    ``roi = total_revenue / subscription_cost`` where ``subscription_cost`` is the price of the
    business's current tariff for the same number of days (30-day price pro-rated). ``roi`` is
    ``null`` when the cost is zero (free tariff) or unknown: the ratio is undefined and JSON has
    no infinity. ``total_revenue`` is in ``currency``.
    """

    period: StatsPeriod
    period_start: datetime
    period_end: datetime
    total_returns: int
    total_revenue: float
    avg_check: float
    tariff: str = Field(description="Tariff in force now (an expired paid plan counts as 'free')")
    currency: str = Field(description="Currency of total_revenue / subscription_cost")
    subscription_cost: float = Field(description="Tariff price for the period; 0 for the free tariff")
    roi: float | None
    returns_by_source: ReturnsBySource

