// 4-digit business codes: PART-XXXX (partner) and KASSA-XXXX (till). Mirrors backend/app/services/numeric_codes.py.
// The user types only the 4 digits. The prefix is added for display only and is stripped when pasted or typed.

export const NUMERIC_CODE_LENGTH = 4

export type CodeType = 'partner' | 'kassa'

const PREFIX: Record<CodeType, string> = { partner: 'PART', kassa: 'KASSA' }
const DIGITS = /^[0-9]{4}$/

// Trim, drop spaces and hyphens, strip the prefix of THIS type (case-insensitive), keep only what is 4 digits.
// Returns null when the input is not a valid code. A prefix of the other type is not stripped, so it stays invalid.
export function normalizeNumericCode(raw: string, type: CodeType): string | null {
  let value = raw.trim().replace(/[\s-]/g, '')
  const prefix = PREFIX[type]
  if (value.slice(0, prefix.length).toUpperCase() === prefix) value = value.slice(prefix.length)
  return DIGITS.test(value) ? value : null
}

// The one place the prefix is added: "1234" -> "PART-1234" / "KASSA-1234".
export function displayCode(code: string, type: CodeType): string {
  return `${PREFIX[type]}-${code}`
}

// What the input may hold while typing: the digits only, capped at 4. Pasted prefixes are removed here too.
export function sanitizeTyping(raw: string, type: CodeType): string {
  const prefix = PREFIX[type]
  const withoutPrefix = raw.replace(/[\s-]/g, '').toUpperCase().startsWith(prefix)
    ? raw.replace(/[\s-]/g, '').slice(prefix.length)
    : raw.replace(/[\s-]/g, '')
  return withoutPrefix.replace(/\D/g, '').slice(0, NUMERIC_CODE_LENGTH)
}
