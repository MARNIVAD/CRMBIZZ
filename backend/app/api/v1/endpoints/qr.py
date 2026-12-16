"""Public QR endpoints (no authentication: the caller is an anonymous customer with the QR code)."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.api.v1.dependencies import DbSession
from app.schemas.qr import QrRegisterRequest, QrRegisterResponse
from app.services import client_service

router = APIRouter(prefix="/qr", tags=["qr"])


@router.post(
    "/register",
    response_model=QrRegisterResponse,
    responses={
        status.HTTP_201_CREATED: {"description": "New client registered"},
        status.HTTP_404_NOT_FOUND: {"description": "Business not found"},
        status.HTTP_403_FORBIDDEN: {"description": "Registration unavailable (tariff limit reached)"},
        status.HTTP_409_CONFLICT: {"description": "telegram_id already taken by another client"},
    },
)
async def register_by_qr(payload: QrRegisterRequest, response: Response, db: DbSession) -> QrRegisterResponse:
    """Register a customer by the business QR token, or refresh the name of an existing one.

    201 when a client was created (``is_new=true``), 200 when an existing one was updated.
    """
    client, business, is_new = await client_service.register_via_qr(
        db,
        payload.qr_token,
        telegram_id=payload.telegram_id,
        first_name=payload.first_name,
        last_name=payload.last_name,
    )
    response.status_code = status.HTTP_201_CREATED if is_new else status.HTTP_200_OK
    return QrRegisterResponse(
        client_id=client.id, is_new=is_new, business_name=business.name, promo_code=client.promo_code
    )
