import type { Campaign, CampaignStatus } from './api'

// The backend's GET /campaigns returns every campaign of the business with no limit/offset/status
// parameters, so filtering and paging happen here.
export const PAGE_SIZE = 20

// Single source of truth for campaign statuses in the UI. The keys are the backend enum values (they go
// to the API unchanged); the labels are what the user reads. Never print the raw enum value.
export const CAMPAIGN_STATUS: Record<CampaignStatus, { label: string; color: string }> = {
  draft: { label: 'Черновик', color: '#8e8e93' },
  scheduled: { label: 'Запланирована', color: '#ff9500' },
  sending: { label: 'Отправка', color: '#007aff' },
  completed: { label: 'Завершена', color: '#34c759' },
  failed: { label: 'Ошибка', color: '#ff3b30' },
}

export function statusLabel(status: CampaignStatus): string {
  return CAMPAIGN_STATUS[status].label
}

export function statusColor(status: CampaignStatus): string {
  return CAMPAIGN_STATUS[status].color
}

// Filter values are backend enum values (or 'all'); only the label is translated.
export type StatusFilter = 'all' | 'draft' | 'sending' | 'completed' | 'failed'

export const STATUS_FILTERS: { value: StatusFilter; label: string }[] = [
  { value: 'all', label: 'Все' },
  { value: 'draft', label: CAMPAIGN_STATUS.draft.label },
  { value: 'sending', label: CAMPAIGN_STATUS.sending.label },
  { value: 'completed', label: CAMPAIGN_STATUS.completed.label },
  { value: 'failed', label: CAMPAIGN_STATUS.failed.label },
]

export function filterCampaigns(campaigns: Campaign[], filter: StatusFilter): Campaign[] {
  return filter === 'all' ? campaigns : campaigns.filter((campaign) => campaign.status === filter)
}

export interface PageSlice<T> {
  items: T[]
  page: number // 0-based, clamped into the valid range
  pageCount: number
}

// Clamps `page`, so deleting items or narrowing the filter can never leave the user on an empty page.
export function paginate<T>(items: T[], page: number, pageSize: number = PAGE_SIZE): PageSlice<T> {
  const pageCount = Math.max(1, Math.ceil(items.length / pageSize))
  const safePage = Math.min(Math.max(0, page), pageCount - 1)
  return { items: items.slice(safePage * pageSize, (safePage + 1) * pageSize), page: safePage, pageCount }
}

const dateFormat = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'short', timeStyle: 'short' })

export function formatCreatedAt(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : dateFormat.format(date)
}

// "Новые сверху": the API order is not guaranteed to be stable across backend changes.
export function newestFirst(campaigns: Campaign[]): Campaign[] {
  return [...campaigns].sort((a, b) => b.created_at.localeCompare(a.created_at))
}
