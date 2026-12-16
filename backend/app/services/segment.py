"""Campaign segments: turn ``Campaign.segment_filter`` into a client query.

Supported keys (anything else is rejected, see :class:`InvalidSegmentFilter`):

* ``status``: ``active`` | ``churned`` | ``vip``
* ``days_since_visit``: ``">30"``, ``">=30"``, ``"<7"``, ``"<=7"``, ``"=14"`` or a bare ``30`` (meaning ``=``).
  Clients that never visited (``last_visit IS NULL``) never match a ``days_since_visit`` condition.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping
from datetime import date, timedelta
from typing import Any

from sqlalchemy import Select, select

from app.core.exceptions import InvalidSegmentFilter
from app.models.client import Client, ClientStatus

_ALLOWED_KEYS = frozenset({"status", "days_since_visit"})
_DAYS_RE = re.compile(r"^(>=|<=|>|<|=)?\s*(\d{1,5})$")


def validate_segment_filter(segment_filter: Mapping[str, Any]) -> None:
    """Raise :class:`InvalidSegmentFilter` unless every key and value is understood."""
    unknown = sorted(set(segment_filter) - _ALLOWED_KEYS)
    if unknown:
        raise InvalidSegmentFilter(
            f"Unsupported segment_filter keys: {', '.join(unknown)} (allowed: {', '.join(sorted(_ALLOWED_KEYS))})"
        )
    if "status" in segment_filter:
        try:
            ClientStatus(segment_filter["status"])
        except ValueError as exc:
            allowed = ", ".join(s.value for s in ClientStatus)
            raise InvalidSegmentFilter(f"segment_filter.status must be one of: {allowed}") from exc
    if "days_since_visit" in segment_filter:
        _parse_days(segment_filter["days_since_visit"])


def _parse_days(raw: Any) -> tuple[str, int]:
    match = _DAYS_RE.match(str(raw).strip()) if not isinstance(raw, bool) else None
    if match is None:
        raise InvalidSegmentFilter('segment_filter.days_since_visit must look like ">30", "<=7" or "14"')
    return match.group(1) or "=", int(match.group(2))


def segment_query(business_id: uuid.UUID, segment_filter: Mapping[str, Any], *, today: date | None = None) -> Select[Any]:
    """``SELECT Client`` for the clients of ``business_id`` matching ``segment_filter``.

    Does NOT filter on ``telegram_id``: the caller decides how to treat clients it can't message.
    """
    validate_segment_filter(segment_filter)
    query = select(Client).where(Client.business_id == business_id)

    if "status" in segment_filter:
        query = query.where(Client.status == ClientStatus(segment_filter["status"]))

    if "days_since_visit" in segment_filter:
        operator, days = _parse_days(segment_filter["days_since_visit"])
        # "N days since the visit" <=> last_visit compared with (today - N); the comparison flips.
        cutoff = (today or date.today()) - timedelta(days=days)
        column = Client.last_visit
        query = query.where(
            {
                ">": column < cutoff,
                ">=": column <= cutoff,
                "<": column > cutoff,
                "<=": column >= cutoff,
                "=": column == cutoff,
            }[operator]
        )

    return query.order_by(Client.created_at, Client.id)
