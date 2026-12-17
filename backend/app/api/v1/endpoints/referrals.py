"""Referral program endpoints (read-only; the numbers are mock values until the reward ledger exists)."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.v1.dependencies import CurrentBusiness, DbSession
from app.models.business import Business
from app.schemas.referral_program import ReferralCodeClaim, ReferralOverview
from app.services import referral_service

router = APIRouter(prefix="/referrals", tags=["referrals"])

# Placeholder shown while the business has no referral code (e.g. created by a raw SQL insert).
FALLBACK_REFERRAL_CODE = "MARNIVAD"


def _overview(business: Business) -> ReferralOverview:
    return ReferralOverview(
        referral_code=business.referral_code or FALLBACK_REFERRAL_CODE,
        has_custom_code=bool(business.referral_code),
        balance=2500,  # MOCK
        registrations=15,  # MOCK
        paid_subscriptions=5,  # MOCK
    )


@router.get("/me", response_model=ReferralOverview)
async def my_referrals(business: CurrentBusiness) -> ReferralOverview:
    """The current business's referral code and mock program figures."""
    return _overview(business)


@router.patch(
    "/me",
    response_model=ReferralOverview,
    responses={
        status.HTTP_409_CONFLICT: {"description": "The code is already set for this business, or it is taken"},
        status.HTTP_422_UNPROCESSABLE_ENTITY: {"description": "Code is not 3-20 chars of A-Z / 0-9"},
    },
)
async def claim_my_referral_code(payload: ReferralCodeClaim, business: CurrentBusiness, db: DbSession) -> ReferralOverview:
    """Claim the business's own referral code. Allowed ONCE: after it is set it can never change."""
    updated = await referral_service.claim_referral_code(db, business, payload.referral_code)
    return _overview(updated)
