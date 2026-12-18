"""Schemas of the referral-link screen (GET /referral-links/me, POST /track/click)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel

from app.models.click_tracking import ClickSource


class LinkStatsOut(BaseModel):
    total_clicks: int
    total_clients: int
    conversion_rate: float


class ReferralLinkOut(BaseModel):
    """What the referral-link screen shows. ``qr_code_svg`` is an SVG document, rendered by the frontend as is."""

    business_id: uuid.UUID
    business_name: str
    referral_link: str
    qr_code_svg: str
    stats: LinkStatsOut


class ClickIn(BaseModel):
    """A visit to a business' link or QR code (public endpoint)."""

    business_id: uuid.UUID
    source: ClickSource


class ClickOut(BaseModel):
    success: bool
