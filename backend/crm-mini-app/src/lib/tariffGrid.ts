// The tariff grid for the Mini App. Mirrors backend/app/core/tariff_grid.py: keep both in sync.
// Every step has the same features; the step is chosen by the number of ACTIVE clients.

export const DEFAULT_CLIENT_LIMIT = 200

// The partner discount: 10% for 3 calendar months, on top of the chosen step (PART-XXXX code).
export const PARTNER_DISCOUNT_PERCENT = 10
export const PARTNER_DISCOUNT_MONTHS = 3

// Share of the limit at which the warning shows (limit_warning) and at which mailings and new codes are blocked.
export const WARNING_SHARE = 0.8
export const BLOCK_SHARE = 1

export interface TariffStep {
  limit: number
  label: string
  monthlyPrice: number // RUB per month
}

export const TARIFF_GRID: readonly TariffStep[] = [
  { limit: 200, label: '200', monthlyPrice: 990 },
  { limit: 500, label: '500', monthlyPrice: 1490 },
  { limit: 1000, label: '1000', monthlyPrice: 1990 },
  { limit: 2500, label: '2500', monthlyPrice: 2990 },
  { limit: 5000, label: '5000', monthlyPrice: 4490 },
]

// Above the last priced step: no price, contact support.
export const ON_REQUEST_LABEL = '5000+'

// The price with the partner discount, in RUB, rounded half-up to kopecks like the backend.
export function discountedPrice(monthlyPrice: number, partnerDiscount: boolean): number {
  if (!partnerDiscount) return monthlyPrice
  return Math.round(monthlyPrice * (100 - PARTNER_DISCOUNT_PERCENT)) / 100
}

// The smallest priced step that covers the active clients, or null when above the last step ("5000+").
export function stepForClients(activeClients: number): TariffStep | null {
  return TARIFF_GRID.find((step) => activeClients <= step.limit) ?? null
}
