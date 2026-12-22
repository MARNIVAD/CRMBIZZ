"""Partner commission rules: base rate 20%, leader 30%, the 10% client discount, and the 12-month window.

The pure rules need no database.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.services.referral_commission import (
    COMMISSION_PERIOD_MONTHS,
    amount_actually_paid,
    commission_for,
    months_since,
    partner_rate,
)

PAID_AT = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("is_leader", "expected"),
    [(False, 20.0), (True, 30.0)],
)
def test_partner_rate_is_20_for_a_regular_partner_and_30_for_a_leader(is_leader: bool, expected: float) -> None:
    assert partner_rate(is_leader) == expected


def test_regular_partner_commission_without_discount() -> None:
    paid = amount_actually_paid(Decimal("1000.00"), None, PAID_AT)
    assert paid == Decimal("1000.00")
    assert commission_for(paid, partner_rate(False)) == Decimal("200.00")


def test_leader_commission_without_discount() -> None:
    paid = amount_actually_paid(Decimal("1000.00"), None, PAID_AT)
    assert commission_for(paid, partner_rate(True)) == Decimal("300.00")


def test_discount_reduces_the_amount_the_commission_is_taken_from() -> None:
    """A client with the 10% discount pays 900; the regular partner's 20% is then 180, not 200."""
    discount_ends = PAID_AT + timedelta(days=60)
    paid = amount_actually_paid(Decimal("1000.00"), discount_ends, PAID_AT)
    assert paid == Decimal("900.00")
    assert commission_for(paid, partner_rate(False)) == Decimal("180.00")


def test_leader_commission_on_a_discounted_payment() -> None:
    discount_ends = PAID_AT + timedelta(days=60)
    paid = amount_actually_paid(Decimal("1000.00"), discount_ends, PAID_AT)
    assert commission_for(paid, partner_rate(True)) == Decimal("270.00")


def test_discount_is_over_after_its_window_so_the_full_amount_counts() -> None:
    expired = PAID_AT - timedelta(days=1)
    assert amount_actually_paid(Decimal("1000.00"), expired, PAID_AT) == Decimal("1000.00")


def test_discount_rounds_to_kopecks() -> None:
    discount_ends = PAID_AT + timedelta(days=60)
    # 333.33 * 0.9 = 299.997 -> 300.00; the commission is taken from that.
    paid = amount_actually_paid(Decimal("333.33"), discount_ends, PAID_AT)
    assert paid == Decimal("300.00")


def test_commission_period_is_12_months_from_attachment() -> None:
    assert COMMISSION_PERIOD_MONTHS == 12
    attached = PAID_AT - timedelta(days=11 * 30)
    assert months_since(attached, PAID_AT) < COMMISSION_PERIOD_MONTHS


def test_commission_period_is_over_after_12_months() -> None:
    attached = PAID_AT - timedelta(days=13 * 30)
    assert months_since(attached, PAID_AT) > COMMISSION_PERIOD_MONTHS
