import { API_BASE } from './config'

// Thin client for the CRM backend.
// Auth: inside Telegram the signed initData goes in X-Telegram-Init-Data (the backend verifies its signature).
// Outside Telegram (local development in a browser) there is no initData, so the dev header X-Debug-Telegram-Id
// is sent instead. The backend accepts that header only when AUTH_STUB_ENABLED=true, which is never true in production.
const DEBUG_TELEGRAM_ID = '622855692'

// The signed initData of the running Mini App, or '' outside Telegram.
export function telegramInitData(): string {
  return window.Telegram?.WebApp?.initData ?? ''
}

// The auth header(s) for a request made outside apiRequest (the components that stream their own fetch).
// Same rule as apiRequest: initData inside Telegram, otherwise the dev header.
export function authHeaders(): Record<string, string> {
  const initData = telegramInitData()
  return initData !== '' ? { 'X-Telegram-Init-Data': initData } : { 'X-Debug-Telegram-Id': DEBUG_TELEGRAM_ID }
}

export type CampaignStatus = 'draft' | 'scheduled' | 'sending' | 'completed' | 'failed'

// Same shape as the backend's CampaignResponse.
export interface Campaign {
  id: string
  name: string
  message_text: string
  segment_filter: Record<string, string>
  status: CampaignStatus
  scheduled_at: string | null
  sent_count: number
  delivered_count: number
  created_at: string
}

export interface CampaignCreateBody {
  name: string
  message_text: string
  segment_filter: Record<string, string>
}

export interface CampaignSendResult {
  status: string
  campaign_id: string
}

export class ApiError extends Error {
  status: number
  // Machine code from the backend body (e.g. "invalid_referral_code"); undefined when the body has none.
  code?: string

  constructor(message: string, status: number, code?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

function codeFromBody(body: unknown): string | undefined {
  const code = (body as { code?: unknown } | null)?.code
  return typeof code === 'string' ? code : undefined
}

// FastAPI answers {"detail": "text"} (domain errors) or {"detail": [{"msg": ...}]} (validation).
function messageFromBody(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (item as { msg?: unknown }).msg)
      .filter((msg): msg is string => typeof msg === 'string')
    if (messages.length > 0) return messages.join('; ')
  }
  return `Ошибка запроса (${status})`
}

// `asTelegramId` acts as another account (the admin panel acts as the platform admin); default is the dev owner.
export async function apiRequest<T>(
  path: string,
  init: { method?: string; body?: unknown; signal?: AbortSignal; asTelegramId?: string } = {},
): Promise<T> {
  // An explicit `asTelegramId` (the admin panel acting as the platform admin) always wins over initData.
  const headers: Record<string, string> =
    init.asTelegramId !== undefined
      ? { Accept: 'application/json', 'X-Debug-Telegram-Id': init.asTelegramId }
      : { Accept: 'application/json', ...authHeaders() }
  if (init.body !== undefined) headers['Content-Type'] = 'application/json'

  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method: init.method ?? 'GET',
      headers,
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      signal: init.signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError('Нет связи с сервером', 0)
  }

  const body: unknown = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(messageFromBody(body, res.status), res.status, codeFromBody(body))
  return body as T
}

export function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

export function errorText(error: unknown): string {
  return error instanceof Error ? error.message : 'Неизвестная ошибка'
}

// Downloads a CSV export. A plain link cannot send the auth headers, so the file is fetched with them and saved
// from a Blob. `path` is relative to API_BASE, like apiRequest's. A non-2xx answer (e.g. 401) throws ApiError.
export async function downloadCsv(path: string, filename: string): Promise<void> {
  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, { headers: authHeaders() })
  } catch {
    throw new ApiError('Нет связи с сервером', 0)
  }
  if (!res.ok) {
    const body: unknown = await res.json().catch(() => null)
    throw new ApiError(messageFromBody(body, res.status), res.status, codeFromBody(body))
  }

  const blob = await res.blob()
  const objectUrl = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(objectUrl)
}
