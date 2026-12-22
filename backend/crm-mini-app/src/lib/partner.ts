import { apiRequest } from './api'

// Mirrors backend/app/schemas/partner.py (GET /partner/stats and GET /partner/transactions).
export interface PartnerStats {
  total_earned: number
  pending_payout: number
  total_referred_clients: number
  my_rate: number // 20 or 30, as a percent
}

export interface PartnerTransaction {
  invoice_id: string
  client_business_id: string
  client_name: string
  paid_at: string | null
  sale_amount: number
  commission_amount: number
}

export interface PartnerTransactionPage {
  items: PartnerTransaction[]
  total: number
  limit: number
  offset: number
}

export function fetchPartnerStats(signal?: AbortSignal): Promise<PartnerStats> {
  return apiRequest<PartnerStats>('/partner/stats', { signal })
}

export function fetchPartnerTransactions(limit: number, offset: number, signal?: AbortSignal): Promise<PartnerTransactionPage> {
  return apiRequest<PartnerTransactionPage>(`/partner/transactions?limit=${limit}&offset=${offset}`, { signal })
}

// Money in rubles with two decimals and a space as the thousands separator (the app's format elsewhere).
export function formatMoney(amount: number): string {
  return `${amount.toLocaleString('ru-RU', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ₽`
}
