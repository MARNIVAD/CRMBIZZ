"""Message journal: read-only list of the business's outgoing messages (newest first)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.v1.dependencies import CurrentBusiness, DbSession
from app.models.client import Client
from app.models.message_log import MessageLog, MessageStatus
from app.schemas.message_log import MessageLogResponse
from app.services.return_service import client_display_name

router = APIRouter(prefix="/message-logs", tags=["message-logs"])


@router.get("", response_model=list[MessageLogResponse])
async def list_message_logs(
    business: CurrentBusiness,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    status: Annotated[MessageStatus | None, Query(description="Filter by delivery status")] = None,
    has_promo: Annotated[bool | None, Query(description="true: only messages with a promo code")] = None,
) -> list[MessageLogResponse]:
    """Last messages of the current business, newest first.

    Read-only. Rows are scoped to the caller's business; the client name comes from a LEFT JOIN so a
    message survives the deletion of its client.
    """
    query = (
        select(MessageLog, Client)
        .outerjoin(Client, Client.id == MessageLog.client_id)
        .where(MessageLog.business_id == business.id)
    )
    if status is not None:
        query = query.where(MessageLog.status == status)
    if has_promo is True:
        query = query.where(MessageLog.promo_code.is_not(None))
    elif has_promo is False:
        query = query.where(MessageLog.promo_code.is_(None))

    rows = await db.execute(
        query.order_by(MessageLog.sent_at.desc(), MessageLog.id).limit(limit).offset(offset)
    )
    return [
        MessageLogResponse(
            id=log.id,
            sent_at=log.sent_at,
            client_name=client_display_name(client) if client is not None else None,
            status=log.status,
            promo_code=log.promo_code,
            is_redeemed=log.is_redeemed,
        )
        for log, client in rows.all()
    ]
