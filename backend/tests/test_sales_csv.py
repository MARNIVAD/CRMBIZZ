"""Unit tests of the sales CSV parser (pure functions, no database)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.core.exceptions import CsvFileTooLarge, InvalidCsvFile
from app.services.sales_csv import (
    MAX_FILE_BYTES,
    MAX_ROWS,
    BadRow,
    SalesRow,
    normalize_phone,
    parse_amount,
    parse_date,
    parse_sales_csv,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("+7 (900) 123-45-67", "79001234567"),
        ("7.900.123.45.67", "79001234567"),
        ("79001234567", "79001234567"),
        ("abc", None),
        ("", None),
        ("12345", None),  # too short
        ("1" * 25, None),  # too long for clients.phone
        ("+٧٩٠٠١٢٣٤٥٦٧", None),  # non-ASCII digits are not accepted
    ],
)
def test_normalize_phone(raw: str, expected: str | None) -> None:
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1250.5", Decimal("1250.50")),
        ("1 250,50", Decimal("1250.50")),
        ("1\u00a0250,5", Decimal("1250.50")),  # non-breaking space (Excel)
        ("0.005", Decimal("0.01")),
        ("99999999.99", Decimal("99999999.99")),
        ("0", None),
        ("-5", None),
        ("abc", None),
        ("NaN", None),
        ("inf", None),
        ("0.004", None),  # rounds to zero
        ("100000000", None),  # does not fit Numeric(10, 2)
        ("1e99", None),  # used to crash Decimal.quantize
        ("1e-99", None),
        ("1,250.50", None),  # ambiguous thousands separator: refuse rather than guess
    ],
)
def test_parse_amount_never_raises(raw: str, expected: Decimal | None) -> None:
    assert parse_amount(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-12-10", date(2026, 12, 10)),
        ("2026-12-10 14:30", date(2026, 12, 10)),
        ("2026-12-10T14:30:00", date(2026, 12, 10)),
        ("2026-13-01", None),
        ("2026-02-30", None),
        ("10.12.2026", None),
        ("2026-12-101", None),
        ("", None),
    ],
)
def test_parse_date(raw: str, expected: date | None) -> None:
    assert parse_date(raw) == expected


def test_rows_are_parsed_and_bad_rows_reported_with_line_numbers() -> None:
    content = "\ufeffDate,PHONE,Amount\n2026-12-10,+7 900 111-22-33,1000\n\nbad,,x\n2026-12-11,79001112233\n".encode()
    rows = list(parse_sales_csv(content))
    assert rows[0] == SalesRow(line=2, day=date(2026, 12, 10), phone="79001112233", amount=Decimal("1000.00"))
    assert rows[1] == BadRow(line=4, reason="invalid date (expected YYYY-MM-DD)")
    assert rows[2] == BadRow(line=5, reason="wrong number of columns")
    assert len(rows) == 3  # the blank line is ignored


def test_header_order_is_free_and_quoted_decimal_comma_works() -> None:
    rows = list(parse_sales_csv(b'amount,date,phone\n"1 500,50",2026-12-10,79001112233\n'))
    assert rows == [SalesRow(line=2, day=date(2026, 12, 10), phone="79001112233", amount=Decimal("1500.50"))]


def test_unterminated_quote_does_not_raise() -> None:
    rows = list(parse_sales_csv(b'date,phone,amount\n2026-12-10,"79001112233,5\n2026-12-11,79001112233,7\n'))
    assert all(isinstance(r, (SalesRow, BadRow)) for r in rows)


@pytest.mark.parametrize(
    "content",
    [b"", b"   \n", b"\xff\xfe\x00bad", b"a,b,c\n1,2,3\n", b"date,phone\n", b"date,phone,amount,extra\n"],
)
def test_file_level_problems_raise(content: bytes) -> None:
    with pytest.raises(InvalidCsvFile):
        list(parse_sales_csv(content))


def test_size_and_row_limits() -> None:
    with pytest.raises(CsvFileTooLarge):
        list(parse_sales_csv(b"x" * (MAX_FILE_BYTES + 1)))
    too_many = b"date,phone,amount\n" + b"2026-12-10,79001112233,1\n" * (MAX_ROWS + 1)
    with pytest.raises(InvalidCsvFile):
        list(parse_sales_csv(too_many))
