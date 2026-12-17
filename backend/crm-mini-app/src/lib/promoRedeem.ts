// Client side of POST /api/v1/promos/redeem. Maps every backend answer to a result the widget can show.
const REDEEM_URL = 'http://localhost:8000/api/v1/promos/redeem'
const DEBUG_TELEGRAM_ID = '123456789' // dev only: the backend accepts this header only with AUTH_STUB_ENABLED

export const PROMO_CODE_LENGTH = 4

export interface RedeemSuccess {
  success: true
  client_name: string
  campaign_name: string
  redeemed_at: string
}

export type RedeemResult =
  | { kind: 'ok'; data: RedeemSuccess }
  | { kind: 'not_found' }
  | { kind: 'already_redeemed' }
  | { kind: 'unauthorized' }
  | { kind: 'server_error' }

// Uppercase, trim, and cap at 4 characters. `maxLength` on the input stops typing and it is not enforced
// for pasted or programmatic values, so the cap is applied here too.
export function normalizeCode(raw: string): string {
  return raw.trim().toUpperCase().slice(0, PROMO_CODE_LENGTH)
}

export async function redeemPromo(code: string, signal?: AbortSignal): Promise<RedeemResult> {
  let res: Response
  try {
    res = await fetch(REDEEM_URL, {
      method: 'POST',
      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        'X-Debug-Telegram-Id': DEBUG_TELEGRAM_ID,
      },
      body: JSON.stringify({ promo_code: normalizeCode(code) }),
      signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    return { kind: 'server_error' } // no connection: the same message as a 500, the user can retry
  }

  if (res.status === 200) {
    return { kind: 'ok', data: (await res.json()) as RedeemSuccess }
  }
  if (res.status === 404) return { kind: 'not_found' }
  if (res.status === 409) return { kind: 'already_redeemed' }
  if (res.status === 401 || res.status === 403) return { kind: 'unauthorized' }
  return { kind: 'server_error' }
}
