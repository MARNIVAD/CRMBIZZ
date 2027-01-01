import { useState, type FormEvent } from 'react'
import { Button, Caption, Input, Section } from '@telegram-apps/telegram-ui'
import { displayCode, normalizeNumericCode, NUMERIC_CODE_LENGTH, sanitizeTyping } from '../lib/numericCodes'
import { attachPartnerCode, codeErrorOf, codeErrorText, type PartnerAttachResult } from '../lib/numericCodeApi'

// The partner's PART-XXXX code, typed by the business at sign-up or on the discount screen. It grants the 10% discount
// for 3 months, once. The badge and the prefix are display only.
export function PartnerCodeAttach({ onAttached }: { onAttached?: (result: PartnerAttachResult) => void }) {
  const [digits, setDigits] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<PartnerAttachResult | null>(null)

  const normalized = normalizeNumericCode(digits, 'partner')
  const canSubmit = normalized !== null && !pending

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (normalized === null || pending) return
    setPending(true)
    setError(null)
    try {
      const result = await attachPartnerCode(normalized)
      setDone(result)
      onAttached?.(result)
    } catch (e) {
      setError(codeErrorText(codeErrorOf(e)))
    } finally {
      setPending(false)
    }
  }

  if (done !== null) {
    return (
      <Section header="Партнёрский код">
        <div className="ui-card">
          <span className="ui-badge ui-badge-part">PART</span>
          <Caption>
            {done.partner_display} применён: скидка {done.discount_percent}% на {done.discount_months} мес.
          </Caption>
        </div>
      </Section>
    )
  }

  return (
    <Section header="Партнёрский код (необязательно)">
      <form onSubmit={submit} noValidate style={{ padding: '12px 16px', display: 'grid', gap: 12 }}>
        <div className="ui-row">
          <span className="ui-badge ui-badge-part">PART</span>
          <Caption>4 цифры кода партнёра дают скидку 10% на 3 мес.</Caption>
        </div>
        <Input
          header="Код партнёра"
          placeholder="1234"
          value={digits}
          inputMode="numeric"
          maxLength={NUMERIC_CODE_LENGTH}
          autoComplete="off"
          disabled={pending}
          onChange={(e) => {
            setDigits(sanitizeTyping(e.target.value, 'partner'))
            setError(null)
          }}
        />
        {normalized !== null && <Caption>Код: {displayCode(normalized, 'partner')}</Caption>}
        {error !== null && (
          <Caption style={{ color: 'var(--ui-danger)' }} role="alert">
            {error}
          </Caption>
        )}
        <Button type="submit" size="m" stretched disabled={!canSubmit} loading={pending}>
          {pending ? 'Проверка…' : 'Применить код'}
        </Button>
      </form>
    </Section>
  )
}
