"""The tariff grid: one source for the client-base steps and their monthly price (backend side).

The frontend mirrors this file in ``crm-mini-app/src/lib/tariffGrid.ts``; keep both in sync.

Every step has the same features (QR entry, promo-code mailings, the kassa redemption KASSA-XXXX, return analytics).
Online booking is not part of any step. The step is chosen by the number of ACTIVE clients (see ``client_limit``).

The 5000+ step has no price: it is "on request" (contact support).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

# The default client limit of the MVP: the first step. Every step's limit is taken from the grid below.
DEFAULT_CLIENT_LIMIT = 200

# A 10% discount for 3 calendar months, applied on top of the chosen step when a PART-XXXX partner code is used.
PARTNER_DISCOUNT_PERCENT = Decimal("10")
PARTNER_DISCOUNT_MONTHS = 3

# Warning and block thresholds, as a share of the client limit.
WARNING_SHARE = Decimal("0.8")  # >= 80%: limit_warning
BLOCK_SHARE = Decimal("1")  # >= 100%: no new mass mailings and no new promo codes


@dataclass(frozen=True, slots=True)
class TariffStep:
    """One paid step: the client limit it covers and its monthly price in RUB."""

    limit: int
    label: str  # shown to the user, e.g. "200"
    monthly_price: Decimal


# The steps with a price. The 5000+ step is NOT here: it has no price (see ON_REQUEST_LIMIT).
TARIFF_GRID: tuple[TariffStep, ...] = (
    TariffStep(limit=200, label="200", monthly_price=Decimal("990")),
    TariffStep(limit=500, label="500", monthly_price=Decimal("1490")),
    TariffStep(limit=1000, label="1000", monthly_price=Decimal("1990")),
    TariffStep(limit=2500, label="2500", monthly_price=Decimal("2990")),
    TariffStep(limit=5000, label="5000", monthly_price=Decimal("4490")),
)

# Above the last priced step: no price, "on request" (contact support).
ON_REQUEST_LABEL = "5000+"
ON_REQUEST_LIMIT = TARIFF_GRID[-1].limit  # the on-request step starts above the last priced limit


def step_for_clients(active_clients: int) -> TariffStep | None:
    """The smallest priced step that covers ``active_clients``, or None when the base is above the last step."""
    for step in TARIFF_GRID:
        if active_clients <= step.limit:
            return step
    return None


def step_for_limit(limit: int) -> TariffStep:
    """The priced step with exactly this limit. Raises ValueError for a limit that is not in the grid."""
    for step in TARIFF_GRID:
        if step.limit == limit:
            return step
    raise ValueError(f"no priced step with limit {limit}")


def discounted_price(monthly_price: Decimal, *, partner_discount: bool) -> Decimal:
    """The monthly price with the partner discount applied on top of the step (10%, rounded to kopecks)."""
    if not partner_discount:
        return monthly_price
    factor = (Decimal(100) - PARTNER_DISCOUNT_PERCENT) / Decimal(100)
    return (monthly_price * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
