"""Partner dashboard endpoints: the caller's own earnings and commission transactions (read-only)."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.v1.dependencies import CurrentBusiness, DbSession
from app.schemas.partner import (
    PartnerStatsOut,
    PartnerTransactionOut,
    PartnerTransactionPage,
)
from app.services import partner_dashboard

router = APIRouter(prefix="/partner", tags=["partner"])


@router.get("/stats", response_model=PartnerStatsOut)
async def partner_stats(business: CurrentBusiness, db: DbSession) -> PartnerStatsOut:
    """Total earned, the amount still to be paid out, the number of referred clients, and the caller's rate."""
    stats = await partner_dashboard.partner_stats(db, business)
    return PartnerStatsOut(
        total_earned=float(stats.total_earned),
        pending_payout=float(stats.pending_payout),
        total_referred_clients=stats.total_referred_clients,
        my_rate=stats.my_rate,
    )


@router.get("/transactions", response_model=PartnerTransactionPage)
async def partner_transactions(
    business: CurrentBusiness,
    db: DbSession,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PartnerTransactionPage:
    """Paid invoices of the businesses this partner referred, with the client, the amount paid and the commission."""
    items, total = await partner_dashboard.partner_transactions(db, business, limit=limit, offset=offset)
    return PartnerTransactionPage(
        items=[
            PartnerTransactionOut(
                invoice_id=item.invoice_id,
                client_business_id=item.client_business_id,
                client_name=item.client_name,
                paid_at=item.paid_at_iso,
                sale_amount=float(item.sale_amount),
                commission_amount=float(item.commission_amount),
            )
            for item in items
        ],
        total=total,
        limit=limit,
        offset=offset,
    )
