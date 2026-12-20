"""CSV export of a business' clients and invoices.

Every query is filtered by the business id of the caller (tenant isolation). The functions here take the
business id as an argument and never read it from the request, so a caller cannot ask for another tenant's data.
"""

from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.client import Client
from app.models.invoice import Invoice

CLIENT_COLUMNS = ("id", "first_name", "last_name", "phone", "telegram_username", "created_at")
INVOICE_COLUMNS = ("id", "amount", "status", "created_at")


def _cell(value: object) -> str:
    """Render one value. Datetimes in ISO form, None as an empty cell, everything else as text."""
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def _to_csv(columns: tuple[str, ...], rows: list[list[object]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    for row in rows:
        writer.writerow([_cell(value) for value in row])
    return buffer.getvalue()


async def clients_csv(db: AsyncSession, business_id: uuid.UUID) -> str:
    """All clients of one business, oldest first."""
    clients = await db.scalars(
        select(Client).where(Client.business_id == business_id).order_by(Client.created_at, Client.id)
    )
    rows = [
        [c.id, c.first_name, c.last_name, c.phone, c.telegram_username, c.created_at] for c in clients
    ]
    return _to_csv(CLIENT_COLUMNS, rows)


async def invoices_csv(db: AsyncSession, business_id: uuid.UUID) -> str:
    """All invoices of one business, oldest first. The amount is written with two decimals."""
    invoices = await db.scalars(
        select(Invoice).where(Invoice.business_id == business_id).order_by(Invoice.created_at, Invoice.id)
    )
    rows = [[i.id, f"{i.amount:.2f}", _status(i.status), i.created_at] for i in invoices]
    return _to_csv(INVOICE_COLUMNS, rows)


def _status(value: object) -> str:
    """The status as stored (paid, pending, failed, ...), whether it is an enum member or already a string."""
    return str(getattr(value, "value", value))
