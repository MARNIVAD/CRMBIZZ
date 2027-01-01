import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Button, Caption, Input, Section } from '@telegram-apps/telegram-ui'
import { PROMO_CODE_LENGTH, normalizeCode, redeemPromo, type RedeemResult, type RedeemSuccess } from '../lib/promoRedeem'
import { KassaCodeRedeem } from './KassaCodeRedeem'

const HISTORY_SIZE = 5

interface HistoryEntry {
  id: number
  time: string
  client: string
  campaign: string
}

const MESSAGE: Record<Exclude<RedeemResult['kind'], 'ok'>, string> = {
  not_found: 'Промокод не найден',
  already_redeemed: 'Промокод уже погашен',
  unauthorized: 'Нет доступа: откройте приложение из Telegram',
  server_error: 'Ошибка сервера, попробуйте позже',
}

const timeFormat = new Intl.DateTimeFormat('ru-RU', { hour: '2-digit', minute: '2-digit' })

function successText(data: RedeemSuccess): string {
  return `Клиент: ${data.client_name}. Кампания: ${data.campaign_name}. Возврат засчитан.`
}

export function PromoRedeem() {
  const [code, setCode] = useState('')
  const [pending, setPending] = useState(false)
  const [outcome, setOutcome] = useState<{ ok: boolean; text: string } | null>(null)
  const [history, setHistory] = useState<HistoryEntry[]>([])
  const inputRef = useRef<HTMLInputElement | null>(null)
  const nextId = useRef(1)

  // Autofocus on load: the widget is usually opened to redeem a code right away.
  useEffect(() => {
    inputRef.current?.focus()
  }, [])

  const normalized = normalizeCode(code)
  const canSubmit = normalized.length === PROMO_CODE_LENGTH && !pending

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (!canSubmit) return
    setPending(true)
    setOutcome(null)

    let result: RedeemResult
    try {
      result = await redeemPromo(normalized)
    } catch {
      // Unexpected throw (not an abort): never let the widget break the whole screen.
      result = { kind: 'server_error' }
    }

    setPending(false)
    if (result.kind === 'ok') {
      setOutcome({ ok: true, text: successText(result.data) })
      setCode('') // ready for the next code
      const entry: HistoryEntry = {
        id: nextId.current++,
        time: timeFormat.format(new Date(result.data.redeemed_at)),
        client: result.data.client_name,
        campaign: result.data.campaign_name,
      }
      setHistory((previous) => [entry, ...previous].slice(0, HISTORY_SIZE))
    } else {
      setOutcome({ ok: false, text: MESSAGE[result.kind] })
    }
    inputRef.current?.focus()
  }

  return (
    <>
    <KassaCodeRedeem />
    <Section header="Погасить промокод">
      <form onSubmit={submit} noValidate style={{ padding: '12px 16px', display: 'grid', gap: 12 }}>
        <Input
          ref={inputRef}
          header="Промокод"
          placeholder="A7X2"
          value={code}
          maxLength={PROMO_CODE_LENGTH}
          autoComplete="off"
          autoCapitalize="characters"
          disabled={pending}
          onChange={(e) => setCode(normalizeCode(e.target.value))}
        />
        <Button type="submit" size="l" stretched disabled={!canSubmit} loading={pending}>
          {pending ? 'Проверка…' : 'Погасить'}
        </Button>
      </form>

      {outcome !== null && (
        <div
          role="status"
          style={{
            margin: '0 16px 12px',
            padding: '10px 12px',
            borderRadius: 10,
            color: '#fff',
            background: outcome.ok ? '#34c759' : '#ff3b30',
            fontSize: 14,
          }}
        >
          {outcome.ok ? '✅ ' : '❌ '}
          {outcome.text}
        </div>
      )}

      {history.length > 0 && (
        <div style={{ padding: '0 16px 12px' }}>
          <Caption>Последние погашения</Caption>
          <ul style={{ listStyle: 'none', padding: 0, margin: '6px 0 0', fontSize: 13 }}>
            {history.map((entry) => (
              <li key={entry.id} style={{ padding: '4px 0', borderBottom: '1px solid var(--tgui--divider)' }}>
                {entry.time} · {entry.client} · {entry.campaign}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Section>
    </>
  )
}
