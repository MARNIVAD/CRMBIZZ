import { apiRequest } from './api'

// Mirrors backend/app/schemas/referral_program.py. The three numbers are MOCK on the backend for now.
export interface ReferralOverview {
  referral_code: string
  has_custom_code: boolean
  balance: number
  registrations: number
  paid_subscriptions: number
}

export function fetchReferralOverview(signal?: AbortSignal): Promise<ReferralOverview> {
  return apiRequest<ReferralOverview>('/referrals/me', { signal })
}

// The backend returns the placeholder MARNIVAD for a business without its own code; `has_custom_code`
// tells the two apart. Claims the code once. Throws ApiError with status 409 (taken or already set) or 400/422 (bad format).
export function claimReferralCode(code: string): Promise<ReferralOverview> {
  return apiRequest<ReferralOverview>('/referrals/me', { method: 'PATCH', body: { referral_code: code } })
}

// Keeps only what the backend accepts: upper-case Latin letters and digits, at most 20 characters.
// Anything else (Cyrillic, spaces, punctuation) is dropped as it is typed, so the field can't hold it.
export function normalizeClaimCode(raw: string): string {
  return raw.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 20)
}

export const CLAIM_CODE_PATTERN = /^[A-Z0-9]{3,20}$/

// Copies the code. Resolves true when the browser accepted it (clipboard may be blocked in some webviews).
export async function copyToClipboard(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    return false
  }
}

// Kopecks are shown when present (33.5 -> "33,50"), whole amounts without decimals ("500").
const moneyFormat = new Intl.NumberFormat('ru-RU', { minimumFractionDigits: 0, maximumFractionDigits: 2 })

export function formatRubles(amount: number): string {
  return `${moneyFormat.format(amount)} ₽`
}
