import { apiRequest } from './api'

// Dev stub: the platform admin account (TELEGRAM_ADMIN_ID in backend/.env). In production the identity comes
// from the signed Telegram init data, the same as the rest of the API (see api.ts).
export const ADMIN_TELEGRAM_ID = '555000333'

// Mirrors backend/app/schemas/admin_panel.py.
export interface AdminOverview {
  total_businesses: number
  total_resellers: number
  total_revenue: number
  pending_payouts: number
}

export interface ResellerRow {
  telegram_id: number
  business_name: string
  referral_code: string
  registrations: number
  paid_subscriptions: number
  balance: number
}

export type SubscriptionStatus = 'active' | 'expired' | 'none'

// Mirrors backend/app/schemas/admin_panel.py AdminBusiness.
export interface AdminBusiness {
  id: string
  telegram_id: number
  name: string
  created_at: string
  subscription_status: SubscriptionStatus
  subscription_months: number
  last_payment_date: string | null
  total_paid: number
  is_reseller: boolean
}

export interface PayoutResult {
  success: boolean
  new_balance: number
}

const asAdmin = { asTelegramId: ADMIN_TELEGRAM_ID }

export function fetchAdminOverview(signal?: AbortSignal): Promise<AdminOverview> {
  return apiRequest<AdminOverview>('/admin/overview', { signal, ...asAdmin })
}

export function fetchResellers(signal?: AbortSignal): Promise<ResellerRow[]> {
  return apiRequest<ResellerRow[]>('/admin/resellers', { signal, ...asAdmin })
}

// All businesses, or only one subscription status (the backend sorts active first, newest first).
export function fetchBusinesses(status: SubscriptionStatus | null, signal?: AbortSignal): Promise<AdminBusiness[]> {
  const query = status === null ? '' : `?status=${status}`
  return apiRequest<AdminBusiness[]>(`/admin/businesses${query}`, { signal, ...asAdmin })
}

// Approves a payout from the reseller's balance. Throws ApiError 422 (insufficient_balance) when too large.
export function createPayout(telegramId: number, amount: number): Promise<PayoutResult> {
  return apiRequest<PayoutResult>(`/admin/resellers/${telegramId}/payout`, {
    method: 'POST',
    body: { amount },
    ...asAdmin,
  })
}

// Used to decide whether the "Админка" link is shown: 200 = admin, 403 = not an admin.
export function probeIsAdmin(signal?: AbortSignal): Promise<boolean> {
  return apiRequest<AdminOverview>('/admin/overview', { signal, ...asAdmin }).then(
    () => true,
    () => false,
  )
}

// Rubles with kopecks when present; same rule as the referral screen.
const moneyFormat = new Intl.NumberFormat('ru-RU', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
export function formatMoney(amount: number): string {
  return `${moneyFormat.format(amount)} ₽`
}
