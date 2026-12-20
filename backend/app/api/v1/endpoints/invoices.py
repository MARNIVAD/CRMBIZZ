"""Invoice endpoints: CSV export of the current business' invoices (the subscription invoices of the CRM)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Response, status

from app.api.v1.dependencies import CurrentBusiness, DbSession
from app.services import csv_export
from app.services.subscription import ensure_active_subscription

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.get(
    "/export",
    response_class=Response,
    responses={status.HTTP_200_OK: {"content": {"text/csv": {}}, "description": "All invoices of the current business as CSV"}},
)
async def export_invoices(business: CurrentBusiness, db: DbSession) -> Response:
    """Download every invoice of the current business as a CSV file (opens in Excel and Google Sheets)."""
    ensure_active_subscription(business)
    body = await csv_export.invoices_csv(db, business.id)
    filename = f"invoices_{date.today().isoformat()}.csv"
    return Response(
        content=body.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
