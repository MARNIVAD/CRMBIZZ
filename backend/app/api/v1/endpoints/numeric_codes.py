"""4-digit code endpoints: kassa redemption (KASSA-XXXX) and partner attachment (PART-XXXX).

The code type is fixed by the endpoint, never taken from the body, so a KASSA code cannot be sent to the partner
endpoint or the other way round.
"""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.v1.dependencies import CurrentBusiness, DbSession
from app.schemas.numeric_codes import (
    KassaRedeemRequest,
    KassaRedeemResponse,
    PartnerAttachRequest,
    PartnerAttachResponse,
)
from app.services import numeric_code_service, partner_promo
from app.services.numeric_codes import CodeType, normalize_numeric_code
from app.services.referral_commission import CLIENT_DISCOUNT_PERCENT, DISCOUNT_MONTHS

router = APIRouter(prefix="/codes", tags=["codes"])


@router.post(
    "/kassa/redeem",
    response_model=KassaRedeemResponse,
    responses={
        status.HTTP_400_BAD_REQUEST: {"description": "Not 4 digits"},
        status.HTTP_404_NOT_FOUND: {"description": "No such kassa code in your business"},
        status.HTTP_409_CONFLICT: {"description": "The code has already been redeemed"},
    },
)
async def redeem_kassa(payload: KassaRedeemRequest, business: CurrentBusiness, db: DbSession) -> KassaRedeemResponse:
    """Redeem a client's KASSA code at the till. Only codes of the caller's own business are found."""
    row = await numeric_code_service.redeem_kassa_code(db, business.id, payload.code)
    await db.commit()
    code = row.code
    return KassaRedeemResponse(
        code=code,
        display=CodeType.KASSA.display(code),
        redeemed_at=row.redeemed_at.isoformat(),
    )


@router.post(
    "/partner/attach",
    response_model=PartnerAttachResponse,
    responses={
        status.HTTP_400_BAD_REQUEST: {"description": "Not 4 digits, or no such active partner"},
        status.HTTP_409_CONFLICT: {"description": "The partner discount was already used by this business"},
    },
)
async def attach_partner(payload: PartnerAttachRequest, business: CurrentBusiness, db: DbSession) -> PartnerAttachResponse:
    """Attach the caller's business to a partner by its PART-XXXX code and grant the 10% discount (once)."""
    partner = await numeric_code_service.resolve_partner_code(db, payload.code)
    code = normalize_numeric_code(payload.code, CodeType.PARTNER)
    assert code is not None  # resolve_partner_code already rejected anything else
    # The existing discount rule (once, 3 months, attachment kept) runs unchanged: one source of the logic.
    locked = await partner_promo.attach_partner_by_id(db, business, partner.id)
    await db.commit()
    return PartnerAttachResponse(
        partner_display=CodeType.PARTNER.display(code),
        discount_percent=CLIENT_DISCOUNT_PERCENT,
        discount_months=DISCOUNT_MONTHS,
        discount_ends_at=locked.discount_ends_at.isoformat(),
    )
