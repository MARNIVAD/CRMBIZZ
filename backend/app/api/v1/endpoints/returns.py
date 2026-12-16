"""Return-tracking endpoints (business owner only)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.v1.dependencies import BusinessOwnerUser, CurrentBusiness, DbSession
from app.schemas.returns import ReturnConfirmRequest, ReturnConfirmResponse, ReturnStatsResponse, StatsPeriod
from app.services import return_service

router = APIRouter(prefix="/returns", tags=["returns"])


@router.post(
    "/confirm",
    response_model=ReturnConfirmResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_404_NOT_FOUND: {"description": "Client not found in your business"},
        status.HTTP_422_UNPROCESSABLE_ENTITY: {"description": "Invalid amount or promo code"},
    },
)
async def confirm_return(
    payload: ReturnConfirmRequest, owner: BusinessOwnerUser, business: CurrentBusiness, db: DbSession
) -> ReturnConfirmResponse:
    """Confirm that a client came back and paid; recorded with ``source='manual'``."""
    event, client = await return_service.confirm_return(db, business, owner.telegram_id, payload)
    return ReturnConfirmResponse(
        return_event_id=event.id,
        client_name=return_service.client_display_name(client),
        check_amount=float(event.check_amount),
        returned_at=event.returned_at,
    )


@router.get(
    "/stats",
    response_model=ReturnStatsResponse,
    responses={status.HTTP_422_UNPROCESSABLE_ENTITY: {"description": "period must be 7d, 30d or 90d"}},
)
async def return_stats(
    business: CurrentBusiness,
    db: DbSession,
    period: Annotated[StatsPeriod, Query(description="Rolling window ending now")] = StatsPeriod.D30,
) -> ReturnStatsResponse:
    """Returns, revenue, average check and ROI of the current business for the last 7/30/90 days."""
    return await return_service.get_return_stats(db, business, period)
