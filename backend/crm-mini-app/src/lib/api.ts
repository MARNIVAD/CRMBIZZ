// Thin client for the CRM backend. Dev auth: the backend accepts X-Debug-Telegram-Id only when
// AUTH_STUB_ENABLED=true; in production this must become the signed X-Telegram-Init-Data header
// (the backend has no Bearer-token auth).
const API_BASE = 'http://localhost:8000/api/v1'
const DEBUG_TELEGRAM_ID = '123456789'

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
  const headers: Record<string, string> = {
    Accept: 'application/json',
    'X-Debug-Telegram-Id': init.asTelegramId ?? DEBUG_TELEGRAM_ID,
  }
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
