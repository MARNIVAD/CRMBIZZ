"""The stored tariffs read their limits and RUB prices from the grid (app/core/tariff_grid.py), the only source of truth.

These are pure checks (no database): they pin the agreed numbers, so a drift between the grid, the quota table and the
billing prices fails here instead of in production.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.core.tariff_grid import TARIFF_GRID, step_for_limit
from app.models.business import Tariff
from app.services.billing_service import PRICES, calculate_price
from app.services.client_service import TARIFF_CLIENT_LIMITS


def test_grid_is_the_agreed_price_list() -> None:
    assert [(step.limit, step.monthly_price) for step in TARIFF_GRID] == [
        (200, Decimal("990")),
        (500, Decimal("1490")),
        (1000, Decimal("1990")),
        (2500, Decimal("2990")),
        (5000, Decimal("4490")),
    ]


@pytest.mark.parametrize(
    ("tariff", "limit"),
    [(Tariff.FREE, 200), (Tariff.START, 200), (Tariff.BUSINESS, 2500)],
)
def test_stored_tariff_limits_come_from_the_grid(tariff: Tariff, limit: int) -> None:
    assert TARIFF_CLIENT_LIMITS[tariff] == limit


def test_stored_tariff_prices_come_from_the_grid() -> None:
    assert PRICES[Tariff.START]["RUB"] == step_for_limit(200).monthly_price == Decimal("990")
    assert PRICES[Tariff.BUSINESS]["RUB"] == step_for_limit(2500).monthly_price == Decimal("2990")


def test_telegram_stars_is_not_priced_any_more() -> None:
    for prices in PRICES.values():
        assert "XTR" not in prices


def test_rub_price_is_prorated_from_the_grid_price() -> None:
    # 30 days is the full monthly price; 15 days is half of it.
    assert calculate_price(Tariff.START, "RUB", 30) == Decimal("990.00")
    assert calculate_price(Tariff.START, "RUB", 15) == Decimal("495.00")


def test_stars_invoice_is_refused_as_an_unpriced_currency() -> None:
    from app.core.exceptions import InvalidPaymentRequest

    with pytest.raises(InvalidPaymentRequest):
        calculate_price(Tariff.START, "XTR", 30)
