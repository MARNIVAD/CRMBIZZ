"""Client endpoints."""


import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, File, Query, Request, Response, UploadFile, status

from app.api.v1.dependencies import BusinessOwnerUser, CurrentBusiness, DbSession
from app.core.config import settings
from app.core.limits import limiter
from app.models.client import Client
from app.schemas.client import ClientCreate, ClientResponse, ClientUpdate
from app.schemas.common import Page
from app.schemas.sales import SalesUploadResult
from app.services import client_service, csv_export, sales_import
from app.services.sales_csv import MAX_FILE_BYTES, ensure_size_limit
from app.services.subscription import ensure_active_subscription

router = APIRouter(prefix="/clients", tags=["clients"])


@router.post(
    "/upload-sales-csv",
    response_model=SalesUploadResult,
    responses={
        status.HTTP_413_REQUEST_ENTITY_TOO_LARGE: {"description": "File is larger than 5 MB"},
        status.HTTP_422_UNPROCESSABLE_ENTITY: {"description": "Not UTF-8 / wrong header / too many rows"},
    },
)
@limiter.limit(lambda: settings.RATE_LIMIT_HEAVY)
async def upload_sales_csv(
    request: Request,
    owner: BusinessOwnerUser,
    business: CurrentBusiness,
    db: DbSession,
    file: Annotated[UploadFile, File(description="CSV with the header `date,phone,amount` (UTF-8, comma-separated)")],
) -> SalesUploadResult:
    """Match a sales CSV to clients and record ReturnEvents for sales that follow a message.

    Bad rows are skipped and reported, they never fail the import.
    """
    content = ensure_size_limit(await file.read(MAX_FILE_BYTES + 1))
    return await sales_import.import_sales_csv(db, business, owner.telegram_id, content)


@router.get(
    "/export",
    response_class=Response,
    responses={status.HTTP_200_OK: {"content": {"text/csv": {}}, "description": "All clients of the current business as CSV"}},
)
async def export_clients(business: CurrentBusiness, db: DbSession) -> Response:
    """Download every client of the current business as a CSV file (opens in Excel and Google Sheets)."""
    ensure_active_subscription(business)
    body = await csv_export.clients_csv(db, business.id)
    filename = f"clients_{date.today().isoformat()}.csv"
    return Response(
        content=body.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("", response_model=Page[ClientResponse])
async def list_clients(
    business: CurrentBusiness,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ClientResponse]:
    """Paginated clients of the current business."""
    items, total = await client_service.list_clients(db, business.id, limit=limit, offset=offset)
    return Page[ClientResponse](
        items=[ClientResponse.model_validate(item) for item in items], total=total, limit=limit, offset=offset
    )


@router.post("", response_model=ClientResponse, status_code=status.HTTP_201_CREATED)
async def create_client(payload: ClientCreate, business: CurrentBusiness, db: DbSession) -> Client:
    """Create a client; 403 when the paid subscription has ended or the tariff's client limit is reached."""
    ensure_active_subscription(business)
    return await client_service.create_client(db, business.id, payload)


@router.get("/{client_id}", response_model=ClientResponse)
async def get_client(client_id: uuid.UUID, business: CurrentBusiness, db: DbSession) -> Client:
    """Get one client."""
    return await client_service.get_client(db, business.id, client_id)


@router.patch("/{client_id}", response_model=ClientResponse)
async def update_client(client_id: uuid.UUID, payload: ClientUpdate, business: CurrentBusiness, db: DbSession) -> Client:
    """Partially update a client."""
    return await client_service.update_client(db, business.id, client_id, payload)


@router.delete("/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_client(client_id: uuid.UUID, business: CurrentBusiness, db: DbSession) -> Response:
    """Delete a client."""
    await client_service.delete_client(db, business.id, client_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
