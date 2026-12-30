import { apiRequest, ApiError } from './api'

// Client side of POST /api/v1/codes/kassa/redeem and POST /api/v1/codes/partner/attach.

export interface KassaRedeemResult {
  success: true
  code: string
  display: string
  redeemed_at: string
}

export interface PartnerAttachResult {
  partner_display: string
  discount_percent: number
  discount_months: number
  discount_ends_at: string
}

export type CodeError =
  | { kind: 'invalid' } // 400 numeric_code_invalid / partner_code_not_found
  | { kind: 'not_found' } // 404
  | { kind: 'already_used' } // 409
  | { kind: 'unavailable' } // network or 5xx

export function codeErrorOf(error: unknown): CodeError {
  if (error instanceof ApiError) {
    if (error.status === 404) return { kind: 'not_found' }
    if (error.status === 409) return { kind: 'already_used' }
    if (error.status === 400) return { kind: 'invalid' }
  }
  return { kind: 'unavailable' }
}

export function codeErrorText(error: CodeError): string {
  switch (error.kind) {
    case 'invalid':
      return 'Введите 4 цифры кода'
    case 'not_found':
      return 'Код не найден'
    case 'already_used':
      return 'Код уже погашен'
    case 'unavailable':
      return 'Нет связи с сервером, попробуйте позже'
  }
}

export function redeemKassaCode(code: string): Promise<KassaRedeemResult> {
  return apiRequest<KassaRedeemResult>('/codes/kassa/redeem', { method: 'POST', body: { code } })
}

export function attachPartnerCode(code: string): Promise<PartnerAttachResult> {
  return apiRequest<PartnerAttachResult>('/codes/partner/attach', { method: 'POST', body: { code } })
}
