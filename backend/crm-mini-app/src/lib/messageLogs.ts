import { apiRequest } from './api'

// Mirrors backend/app/schemas/message_log.py. Status values are the backend enum (sent | delivered | failed | blocked | pending).
export type MessageDeliveryStatus = 'pending' | 'sent' | 'delivered' | 'failed' | 'blocked'

export interface MessageLogEntry {
  id: string
  sent_at: string
  client_name: string | null // null when the client was deleted
  status: MessageDeliveryStatus
  promo_code: string | null
  is_redeemed: boolean
}

export const JOURNAL_LIMIT = 50

// Labels are Russian; values stay the backend enum (sent to the API unchanged).
export const DELIVERY_STATUS: Record<MessageDeliveryStatus, { label: string; color: string }> = {
  pending: { label: 'В очереди', color: '#8e8e93' },
  sent: { label: 'Отправлено', color: '#007aff' },
  delivered: { label: 'Доставлено', color: '#34c759' },
  failed: { label: 'Ошибка', color: '#ff3b30' },
  blocked: { label: 'Заблокировано', color: '#ff9500' },
}

export type StatusFilterValue = 'all' | MessageDeliveryStatus
export type PromoFilterValue = 'all' | 'with' | 'without'

export const STATUS_FILTER_OPTIONS: { value: StatusFilterValue; label: string }[] = [
  { value: 'all', label: 'Все статусы' },
  { value: 'sent', label: DELIVERY_STATUS.sent.label },
  { value: 'delivered', label: DELIVERY_STATUS.delivered.label },
  { value: 'failed', label: DELIVERY_STATUS.failed.label },
  { value: 'blocked', label: DELIVERY_STATUS.blocked.label },
  { value: 'pending', label: DELIVERY_STATUS.pending.label },
]

export const PROMO_FILTER_OPTIONS: { value: PromoFilterValue; label: string }[] = [
  { value: 'all', label: 'С промокодом и без' },
  { value: 'with', label: 'Только с промокодом' },
  { value: 'without', label: 'Только без промокода' },
]

// The status filter goes to the API; the promo filter is a boolean query param, so "all" sends nothing.
export function buildJournalQuery(status: StatusFilterValue, promo: PromoFilterValue): string {
  const params = new URLSearchParams({ limit: String(JOURNAL_LIMIT), offset: '0' })
  if (status !== 'all') params.set('status', status)
  if (promo === 'with') params.set('has_promo', 'true')
  if (promo === 'without') params.set('has_promo', 'false')
  return `/message-logs?${params.toString()}`
}

export function fetchMessageLogs(status: StatusFilterValue, promo: PromoFilterValue, signal?: AbortSignal) {
  return apiRequest<MessageLogEntry[]>(buildJournalQuery(status, promo), { signal })
}

export function redeemLabel(entry: MessageLogEntry): string {
  if (entry.promo_code === null) return '—'
  return entry.is_redeemed ? 'Погашен' : 'Нет'
}

const dateTime = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'short', timeStyle: 'short' })

export function formatSentAt(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : dateTime.format(date)
}
