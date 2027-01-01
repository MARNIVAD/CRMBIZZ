import { useState, type FormEvent } from 'react'
import { Button, Caption, Input, Section } from '@telegram-apps/telegram-ui'
import { displayCode, normalizeNumericCode, NUMERIC_CODE_LENGTH, sanitizeTyping } from '../lib/numericCodes'
import { codeErrorOf, codeErrorText, redeemKassaCode, type KassaRedeemResult } from '../lib/numericCodeApi'

// Till redemption of a client's KASSA-XXXX code. The client shows 4 digits; the badge and the prefix are display only.
export function KassaCodeRedeem() {
  const [digits, setDigits] = useState('')
  const [pending, setPending] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)

  const normalized = normalizeNumericCode(digits, 'kassa')
  const canSubmit = normalized !== null && !pending

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (normalized === null || pending) return
    setPending(true)
    setMessage(null)
    try {
      const result: KassaRedeemResult = await redeemKassaCode(normalized)
      setMessage({ ok: true, text: `${result.display} погашен` })
      setDigits('')
    } catch (e) {
      setMessage({ ok: false, text: codeErrorText(codeErrorOf(e)) })
    } finally {
      setPending(false)
    }
  }

  return (
    <Section header="Касса">
      <form onSubmit={submit} noValidate style={{ padding: '12px 16px', display: 'grid', gap: 12 }}>
        <div className="ui-row">
          <span className="ui-badge ui-badge-kassa">KASSA</span>
          <Caption>Попросите клиента назвать 4 цифры кода</Caption>
        </div>
        <Input
          header="Код клиента"
          placeholder="1234"
          value={digits}
          inputMode="numeric"
          maxLength={NUMERIC_CODE_LENGTH}
          autoComplete="off"
          disabled={pending}
          onChange={(e) => setDigits(sanitizeTyping(e.target.value, 'kassa'))}
        />
        {normalized !== null && <Caption>Код: {displayCode(normalized, 'kassa')}</Caption>}
        <Button type="submit" size="l" stretched disabled={!canSubmit} loading={pending}>
          {pending ? 'Проверка…' : 'Погасить'}
        </Button>
        {message !== null && (
          <Caption style={{ color: message.ok ? 'var(--ui-accent)' : 'var(--ui-danger)' }} role="status">
            {message.text}
          </Caption>
        )}
      </form>
    </Section>
  )
}
