"""Schema of GET /limits/me: the live client base against the limit, for the tariffs screen."""

from __future__ import annotations

from pydantic import BaseModel


class ClientLimitResponse(BaseModel):
    limit: int
    active: int
    sleeping: int  # shown as a filter, never deleted; not counted toward the limit
    limit_warning: bool  # at or above 80% of the limit
    limit_reached: bool  # at or above 100%: mass mailings and new promo codes are blocked
