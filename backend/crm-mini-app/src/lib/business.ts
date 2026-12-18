import { apiRequest, ApiError } from './api'

// Mirrors backend/app/schemas/business.py BusinessCreate and BusinessResponse (only the fields the form uses).
export interface BusinessCreateBody {
  name: string
  referral_code?: string
}

export interface BusinessCreated {
  id: string
  name: string
  referral_code: string | null
}

// The partner code the user types: spaces removed and upper-cased, the same normalisation as the backend.
export function normalizePartnerCode(value: string): string {
  return value.replace(/\s+/g, '').toUpperCase()
}

// Registers the caller's business. The backend answers 400 with code "invalid_referral_code" for an unknown partner code.
export function createBusiness(body: BusinessCreateBody): Promise<BusinessCreated> {
  return apiRequest<BusinessCreated>('/businesses', { method: 'POST', body })
}

// Whether the caller already has a business. 404 (or an error saying so) means no business yet.
export function fetchMyBusiness(signal?: AbortSignal): Promise<BusinessCreated | null> {
  return apiRequest<BusinessCreated>('/businesses/me', { signal }).catch((e: unknown) => {
    if (e instanceof ApiError && e.status === 404) return null
    throw e
  })
}
