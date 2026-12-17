"""Promo-code endpoints (business owner only)."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.v1.dependencies import CurrentBusiness, DbSession
from app.schemas.promos import RedeemRequest, RedeemResponse
from app.services import promo_service

router = APIRouter(prefix="/promos", tags=["promos"])


@router.post(
    "/redeem",
    response_model=RedeemResponse,
    responses={
        status.HTTP_404_NOT_FOUND: {"description": "No such promo code in your business"},
        status.HTTP_409_CONFLICT: {"description": "The promo code has already been redeemed"},
        status.HTTP_422_UNPROCESSABLE_ENTITY: {"description": "promo_code must be exactly 4 characters"},
    },
)
async def redeem_promo(payload: RedeemRequest, business: CurrentBusiness, db: DbSession) -> RedeemResponse:
    """Redeem the promo code a client received in a campaign message (once)."""
    return await promo_service.redeem(db, business.id, payload.promo_code)
