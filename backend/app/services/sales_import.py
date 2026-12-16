"""Sales CSV import: match rows to clients, attribute them to a recent message, record ReturnEvents."""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, tzinfo
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.business import Business
from app.models.client import Client
from app.models.message_log import MessageLog, MessageStatus
from app.models.return_event import ReturnEvent, ReturnSource
from app.schemas.sales import RowIssue, SalesUploadResult
from app.services.sales_csv import BadRow, SalesRow, normalize_phone, parse_sales_csv

#: A sale counts as a "return" if the client was messaged within this many days before it.
ATTRIBUTION_WINDOW_DAYS = 30
MAX_REPORTED_ISSUES = 20
_DELIVERED_STATUSES = (MessageStatus.SENT, MessageStatus.DELIVERED)  # pending/failed/blocked never reached the client

R_NOT_FOUND = "client not found"
R_AMBIGUOUS = "several clients share this phone"
R_NO_MESSAGE = f"no message in the {ATTRIBUTION_WINDOW_DAYS} days before the sale"
R_DUPLICATE = "duplicate (same client, day and amount already recorded)"
R_FUTURE = "date is in the future"
R_DB_REJECTED = "rejected by the database"


def business_tz(business: Business) -> tzinfo:
    """The business's timezone (UTC if the stored name is unknown)."""
    try:
        return ZoneInfo(business.timezone)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return ZoneInfo("UTC")


def day_start(day: date, tz: tzinfo) -> datetime:
    """Local midnight of ``day`` as an aware datetime."""
    return datetime.combine(day, time.min, tzinfo=tz)


async def _phone_index(db: AsyncSession, business_id: uuid.UUID) -> dict[str, list[uuid.UUID]]:
    """normalised phone -> client ids, for the whole business (one query instead of one per row).

    Stored phones are normalised the same way as CSV phones, so ``+7 900 ...`` and ``7900...`` match.
    """
    index: dict[str, list[uuid.UUID]] = defaultdict(list)
    result = await db.execute(
        select(Client.id, Client.phone).where(Client.business_id == business_id, Client.phone.is_not(None))
    )
    for client_id, phone in result:
        normalised = normalize_phone(phone or "")
        if normalised:
            index[normalised].append(client_id)
    return index


async def _find_attributable_message(
    db: AsyncSession, business_id: uuid.UUID, client_id: uuid.UUID, day: date, tz: tzinfo
) -> uuid.UUID | None:
    """Latest delivered message sent in ``[day-30d, end of day)``: it may have brought the client back."""
    window_start = day_start(day - timedelta(days=ATTRIBUTION_WINDOW_DAYS), tz)
    window_end = day_start(day + timedelta(days=1), tz)
    return await db.scalar(
        select(MessageLog.id)
        .where(
            MessageLog.business_id == business_id,
            MessageLog.client_id == client_id,
            MessageLog.status.in_(_DELIVERED_STATUSES),
            MessageLog.sent_at >= window_start,
            MessageLog.sent_at < window_end,
        )
        .order_by(MessageLog.sent_at.desc())
        .limit(1)
    )


async def _is_duplicate(db: AsyncSession, client_id: uuid.UUID, day: date, amount: Decimal, tz: tzinfo) -> bool:
    """Is there already a return of this client with this amount on this (local) day?

    Compares a timestamp range instead of ``returned_at::date`` so the "day" is the business's
    local day, not the UTC day. Manual confirmations count too (they could be the same sale).
    """
    start, end = day_start(day, tz), day_start(day + timedelta(days=1), tz)
    found = await db.scalar(
        select(ReturnEvent.id)
        .where(
            ReturnEvent.client_id == client_id,
            ReturnEvent.check_amount == amount,
            ReturnEvent.returned_at >= start,
            ReturnEvent.returned_at < end,
        )
        .limit(1)
    )
    return found is not None


async def _import_row(
    db: AsyncSession,
    business: Business,
    tz: tzinfo,
    today: date,
    phones: dict[str, list[uuid.UUID]],
    row: SalesRow,
    uploaded_by: int,
) -> ReturnEvent | str:
    """Process one valid row. Returns the created event, or the reason the row was skipped."""
    if row.day > today:
        return R_FUTURE
    client_ids = phones.get(row.phone, [])
    if not client_ids:
        return R_NOT_FOUND
    if len(client_ids) > 1:
        return R_AMBIGUOUS  # never guess which client a sale belongs to
    client_id = client_ids[0]

    message_id = await _find_attributable_message(db, business.id, client_id, row.day, tz)
    if message_id is None:
        return R_NO_MESSAGE
    if await _is_duplicate(db, client_id, row.day, row.amount, tz):
        return R_DUPLICATE

    event = ReturnEvent(
        business_id=business.id,
        client_id=client_id,
        message_log_id=message_id,
        check_amount=row.amount,
        confirmed_by_admin=uploaded_by,
        source=ReturnSource.CSV_UPLOAD,
        returned_at=day_start(row.day, tz),
    )
    async with db.begin_nested():  # a rejected insert must only undo this row
        db.add(event)
        await db.flush()
    return event


async def import_sales_csv(
    db: AsyncSession, business: Business, uploaded_by_telegram_id: int, content: bytes
) -> SalesUploadResult:
    """Import ``date,phone,amount`` rows as ReturnEvents (``source='csv_upload'``).

    A row becomes a return only if its phone matches exactly one client of the business AND that
    client was sent a message in the 30 days before the sale (see ``ATTRIBUTION_WINDOW_DAYS``) AND
    the same (client, day, amount) isn't recorded yet. Every other row is *skipped* with a reason;
    a bad row never aborts the import. File-level problems raise before anything is written.

    The business row is locked for the duration, so two concurrent uploads of the same file can't
    both pass the duplicate check.

    Raises:
        InvalidCsvFile, CsvFileTooLarge: the file as a whole is unusable.
    """
    parsed = list(parse_sales_csv(content))  # file-level errors surface here, before any DB work

    await db.execute(select(Business.id).where(Business.id == business.id).with_for_update())
    tz = business_tz(business)
    today = datetime.now(tz).date()
    phones = await _phone_index(db, business.id)

    matched = 0
    revenue = Decimal("0")
    reasons: Counter[str] = Counter()
    issues: list[RowIssue] = []

    def skip(line: int, reason: str) -> None:
        reasons[reason] += 1
        if len(issues) < MAX_REPORTED_ISSUES:
            issues.append(RowIssue(line=line, reason=reason))

    for item in parsed:
        if isinstance(item, BadRow):
            skip(item.line, item.reason)
            continue
        try:
            outcome = await _import_row(db, business, tz, today, phones, item, uploaded_by_telegram_id)
        except (IntegrityError, DataError):
            # Only data-level rejections are row problems. Connection/operational errors are NOT
            # caught: they must fail the request instead of reporting "everything skipped".
            skip(item.line, R_DB_REJECTED)
            continue
        if isinstance(outcome, str):
            skip(item.line, outcome)
        else:
            matched += 1
            revenue += outcome.check_amount

    return SalesUploadResult(
        processed=len(parsed),
        matched=matched,
        skipped=len(parsed) - matched,
        total_revenue=float(revenue),
        skipped_reasons=dict(reasons),
        issues=issues,
    )

