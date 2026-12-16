"""Pure parsing of the sales CSV (no database): ``date,phone,amount``.

Row-level problems never raise: they are yielded as :class:`BadRow` so one bad line can't
abort an import. File-level problems (encoding, header, size) raise :class:`InvalidCsvFile`.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from app.core.exceptions import CsvFileTooLarge, InvalidCsvFile

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000
EXPECTED_HEADER = ("date", "phone", "amount")
MAX_AMOUNT = Decimal("99999999.99")  # Numeric(10, 2)
MIN_PHONE_DIGITS = 6
MAX_PHONE_DIGITS = 19  # clients.phone is String(20): up to 19 digits + optional "+"

_CENT = Decimal("0.01")
_PHONE_NOISE = re.compile(r"[\s()\-.+]")  # spaces, brackets, hyphens, dots, plus


@dataclass(frozen=True, slots=True)
class SalesRow:
    """A syntactically valid CSV row."""

    line: int
    day: date
    phone: str  # normalised: digits only
    amount: Decimal  # > 0, 2 decimal places


@dataclass(frozen=True, slots=True)
class BadRow:
    """A row that can't be used, with the reason (also used as the ``skipped_reasons`` key)."""

    line: int
    reason: str


def normalize_phone(raw: str) -> str | None:
    """Digits only: ``+7 (900) 123-45-67`` -> ``79001234567``; ``None`` if it's not a phone number."""
    cleaned = _PHONE_NOISE.sub("", raw)
    if not cleaned.isascii() or not cleaned.isdigit():
        return None
    if not MIN_PHONE_DIGITS <= len(cleaned) <= MAX_PHONE_DIGITS:
        return None
    return cleaned


def parse_amount(raw: str) -> Decimal | None:
    """``1 250,50`` / ``1250.5`` -> ``Decimal('1250.50')``; ``None`` if invalid, not positive or too big."""
    cleaned = raw.strip().replace("\u00a0", "").replace(" ", "")
    if cleaned.count(",") == 1 and "." not in cleaned:
        cleaned = cleaned.replace(",", ".")  # decimal comma (1250,50)
    try:
        value = Decimal(cleaned)
        if not value.is_finite() or value <= 0 or value > MAX_AMOUNT:
            return None  # checked BEFORE quantize: quantize raises on huge exponents such as 1e99
        value = value.quantize(_CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None
    if value <= 0 or value > MAX_AMOUNT:  # e.g. 0.004 -> 0.00, or 99999999.999 -> 100000000.00
        return None
    return value


def parse_date(raw: str) -> date | None:
    """ISO ``YYYY-MM-DD`` (a trailing time part is ignored); ``None`` if invalid."""
    text = raw.strip()
    if len(text) > 10 and text[10] not in (" ", "T"):
        return None  # e.g. "2026-12-101" or "2026-12-10garbage"
    try:
        return datetime.strptime(text[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def ensure_size_limit(content: bytes) -> bytes:
    """Raise :class:`CsvFileTooLarge` if ``content`` exceeds :data:`MAX_FILE_BYTES`."""
    if len(content) > MAX_FILE_BYTES:
        raise CsvFileTooLarge(f"CSV file is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB")
    return content


def _decode(content: bytes) -> str:
    ensure_size_limit(content)
    if not content.strip():
        raise InvalidCsvFile("The file is empty")
    try:
        return content.decode("utf-8-sig")  # tolerate the BOM Excel adds
    except UnicodeDecodeError as exc:
        raise InvalidCsvFile("The file must be UTF-8 encoded") from exc


def parse_sales_csv(content: bytes) -> Iterator[SalesRow | BadRow]:
    """Yield one :class:`SalesRow` or :class:`BadRow` per data row (blank lines are ignored).

    The header ``date,phone,amount`` is required (case-insensitive, any column order).

    Raises:
        InvalidCsvFile / CsvFileTooLarge: the file as a whole is unusable.
    """
    text = _decode(content)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=",", strict=False)
    try:
        header = next(reader)
    except (StopIteration, csv.Error) as exc:
        raise InvalidCsvFile("The file has no header") from exc

    names = [cell.strip().lower() for cell in header]
    if sorted(names) != sorted(EXPECTED_HEADER):
        raise InvalidCsvFile(f"Header must be exactly: {','.join(EXPECTED_HEADER)} (got: {','.join(names)})")
    idx = {name: names.index(name) for name in EXPECTED_HEADER}

    rows_seen = 0
    while True:
        try:
            row = next(reader)
        except StopIteration:
            return
        except csv.Error as exc:  # malformed quoting etc.: the reader can continue with the next line
            yield BadRow(reader.line_num, f"unreadable row ({exc})")
            continue

        if not row or not any(cell.strip() for cell in row):
            continue  # blank line
        rows_seen += 1
        if rows_seen > MAX_ROWS:
            raise InvalidCsvFile(f"Too many rows: at most {MAX_ROWS} per file")

        line = reader.line_num
        if len(row) != len(EXPECTED_HEADER):
            yield BadRow(line, "wrong number of columns")
            continue
        day = parse_date(row[idx["date"]])
        if day is None:
            yield BadRow(line, "invalid date (expected YYYY-MM-DD)")
            continue
        phone = normalize_phone(row[idx["phone"]])
        if phone is None:
            yield BadRow(line, "invalid phone")
            continue
        amount = parse_amount(row[idx["amount"]])
        if amount is None:
            yield BadRow(line, "invalid amount")
            continue
        yield SalesRow(line=line, day=day, phone=phone, amount=amount)
