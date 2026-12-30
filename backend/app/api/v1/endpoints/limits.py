"""Client-base limit of the current business (the tariffs screen reads it)."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.dependencies import CurrentBusiness, DbSession
from app.core.tariff_grid import DEFAULT_CLIENT_LIMIT
from app.schemas.client_limit import ClientLimitResponse
from app.services.client_limit import client_limit_state

router = APIRouter(prefix="/limits", tags=["limits"])


@router.get("/me", response_model=ClientLimitResponse)
async def my_client_limit(business: CurrentBusiness, db: DbSession) -> ClientLimitResponse:
    """Live clients of the caller's business against the default limit (200)."""
    state = await client_limit_state(db, business.id, limit=DEFAULT_CLIENT_LIMIT)
    return ClientLimitResponse(
        limit=state.limit,
        active=state.active,
        sleeping=state.sleeping,
        limit_warning=state.limit_warning,
        limit_reached=state.limit_reached,
    )
