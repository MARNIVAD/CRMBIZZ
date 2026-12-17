// Segment choices of the "create campaign" form -> the backend's `segment_filter`.
// The backend understands only `status` (active | churned | vip) and `days_since_visit`
// (">30", "<=7", "14"); an empty object means "every client of the business".
export type SegmentKind = 'all' | 'active' | 'inactive' | 'days'
export type DaysOperator = '>' | '>=' | '<' | '<='

export const SEGMENT_OPTIONS: { value: SegmentKind; label: string }[] = [
  { value: 'all', label: 'Все клиенты' },
  { value: 'active', label: 'Активные' },
  { value: 'inactive', label: 'Неактивные (ушедшие)' },
  { value: 'days', label: 'По дням с последнего визита' },
]

export const DAYS_OPERATORS: { value: DaysOperator; label: string }[] = [
  { value: '>', label: 'больше' },
  { value: '>=', label: 'не меньше' },
  { value: '<', label: 'меньше' },
  { value: '<=', label: 'не больше' },
]

export const MAX_DAYS = 3650

export function parseDays(raw: string): number | null {
  if (!/^\d{1,5}$/.test(raw.trim())) return null
  const days = Number(raw)
  return days >= 1 && days <= MAX_DAYS ? days : null
}

// Returns null when the days condition is chosen but the number is not valid (the form shows an error).
export function buildSegmentFilter(kind: SegmentKind, operator: DaysOperator, daysRaw: string): Record<string, string> | null {
  switch (kind) {
    case 'all':
      return {}
    case 'active':
      return { status: 'active' }
    case 'inactive':
      return { status: 'churned' }
    case 'days': {
      const days = parseDays(daysRaw)
      return days === null ? null : { days_since_visit: `${operator}${days}` }
    }
  }
}

// The text a client will see: only the placeholder differs from what the owner typed.
export function previewMessage(text: string, code = 'A7X2'): string {
  return text.includes('{promo_code}') ? text.split('{promo_code}').join(code) : `${text}\n\nТвой промокод: ${code}`
}
