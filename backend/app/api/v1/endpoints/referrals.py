"""Referral program endpoints (read-only; the numbers are mock values until the reward ledger exists)."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.v1.dependencies import CurrentBusiness, DbSession
from app.models.business import Business
from app.schemas.referral_program import ReferralCodeClaim, ReferralOverview, ReferredPeriodOut
from app.services import referral_service, referral_stats

router = APIRouter(prefix="/referrals", tags=["referrals"])

# Placeholder shown while the business has no referral code (e.g. created by a raw SQL insert).
FALLBACK_REFERRAL_CODE = "MARNIVAD"


async def _overview(db: DbSession, business: Business) -> ReferralOverview:
    figures = await referral_stats.referral_figures(db, business.id)
    periods = await referral_stats.referred_periods(db, business.id)
    return ReferralOverview(
        referral_code=business.referral_code or FALLBACK_REFERRAL_CODE,
        has_custom_code=bool(business.referral_code),
        balance=float(figures.balance),
        registrations=figures.registrations,
        paid_subscriptions=figures.paid_subscriptions,
        referred=[
            ReferredPeriodOut(
                business_id=period.business_id,
                registered_at=period.registered_at,
                months_remaining=period.months_remaining,
            )
            for period in periods
        ],
    )


@router.get("/me", response_model=ReferralOverview)
async def my_referrals(business: CurrentBusiness, db: DbSession) -> ReferralOverview:
    """The current business's referral code and its real referral figures."""
    return await _overview(db, business)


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
    return await _overview(db, updated)
