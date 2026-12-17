"""Schemas of the read-only message journal (GET /message-logs)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.message_log import MessageStatus


class MessageLogResponse(BaseModel):
    """One outgoing message as shown in the journal.

    ``client_name`` is "First Last" of the client, or None if the client was deleted (the log survives).
    ``promo_code`` is None when the message carried no code (or it was dropped after a failed send).
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sent_at: datetime
    client_name: str | None
    status: MessageStatus
    promo_code: str | None
    is_redeemed: bool
