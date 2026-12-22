"""Partner promo-code endpoint: the client applies a partner's code for the 10% discount (once)."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.v1.dependencies import CurrentBusiness, DbSession
from app.schemas.promo_partner import PartnerPromoResult, PartnerPromoValidate
from app.services import partner_promo
from app.services.referral_commission import CLIENT_DISCOUNT_PERCENT, DISCOUNT_MONTHS

router = APIRouter(prefix="/promo", tags=["partner"])


@router.post(
    "/validate",
    response_model=PartnerPromoResult,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_400_BAD_REQUEST: {"description": "Unknown partner promo code or inactive partner"},
        status.HTTP_409_CONFLICT: {"description": "The business already used a partner discount"},
    },
)
async def validate_partner_promo(
    payload: PartnerPromoValidate, business: CurrentBusiness, db: DbSession
) -> PartnerPromoResult:
    """Apply a partner's promo code to the caller's business: 10% off the tariff for 3 months, granted once.

    The business is the caller's own (never a body field). Attaching to the partner happens only if the business
    has no partner yet; an existing attachment is kept.
    """
    locked = await partner_promo.apply_partner_promo(db, business, payload.promo_code)
    await db.commit()
    return PartnerPromoResult(
        discount_percent=CLIENT_DISCOUNT_PERCENT,
        discount_months=DISCOUNT_MONTHS,
        discount_ends_at=locked.discount_ends_at.isoformat(),
    )
