import { ApiError } from './api'

// Backend code for a key action refused because the paid subscription has ended (403, subscription_expired).
export const SUBSCRIPTION_EXPIRED = 'subscription_expired'

export function isSubscriptionExpired(error: unknown): boolean {
  return error instanceof ApiError && error.code === SUBSCRIPTION_EXPIRED
}

// Renewal happens in the bot (the owner gets the payment button there). Empty = the bot link is not configured.
const BOT_USERNAME = (import.meta.env.VITE_BOT_USERNAME ?? '').replace(/^@/, '')

export function renewalUrl(): string | null {
  return BOT_USERNAME === '' ? null : `https://t.me/${BOT_USERNAME}`
}
