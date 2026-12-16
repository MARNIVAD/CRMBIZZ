"""Statistics endpoints (STUB)."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.v1.dependencies import CurrentBusiness, DbSession
from app.services import client_service

router = APIRouter(prefix="/stats", tags=["stats"])


class StatsOverview(BaseModel):
    """Placeholder dashboard numbers."""

    clients_total: int
    messages_sent: int = 0
    retention_rate: float | None = None


@router.get("/overview", response_model=StatsOverview)
async def overview(business: CurrentBusiness, db: DbSession) -> StatsOverview:
    """STUB: only the client count is real; the rest arrives with the retention engine."""
    return StatsOverview(clients_total=await client_service.count_clients(db, business.id))
