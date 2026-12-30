import { useEffect, useState, type FormEvent } from 'react'
import { Button, Caption, Input, Section } from '@telegram-apps/telegram-ui'
import { apiRequest, errorText, isAbort } from '../lib/api'
import { DEFAULT_CLIENT_LIMIT, ON_REQUEST_LABEL, PARTNER_DISCOUNT_MONTHS, PARTNER_DISCOUNT_PERCENT, TARIFF_GRID, discountedPrice, stepForClients } from '../lib/tariffGrid'
import { normalizeNumericCode, displayCode, sanitizeTyping, NUMERIC_CODE_LENGTH } from '../lib/numericCodes'
import { attachPartnerCode, codeErrorOf, codeErrorText, type PartnerAttachResult } from '../lib/numericCodeApi'
import { ErrorBanner } from './ErrorBanner'
import { PageHeader } from './PageHeader'

// Same shape as backend GET /api/v1/limits/me.
interface ClientLimit {
  limit: number
  active: number
  sleeping: number
  limit_warning: boolean
  limit_reached: boolean
}

const SUPPORT_URL = 'https://t.me/srmbizz_support'
const PAYMENT_STUB = 'Оплата через Prodamus будет подключена позже'

// The slider positions: the priced steps, then the "5000+" (on request) position.
const POSITIONS = [...TARIFF_GRID.map((step) => step.label), ON_REQUEST_LABEL]

function formatRub(value: number): string {
  return `${value.toLocaleString('ru-RU')} ₽`
}

export function Tariffs() {
  const [limit, setLimit] = useState<ClientLimit | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  // The slider position chosen by the user; until they move it, the step the live base needs.
  const [chosen, setChosen] = useState<number | null>(null)
  const [partner, setPartner] = useState<PartnerAttachResult | null>(null)
  const [code, setCode] = useState('')
  const [codeError, setCodeError] = useState<string | null>(null)
  const [codeBusy, setCodeBusy] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    apiRequest<ClientLimit>('/limits/me', { signal: controller.signal })
      .then((data) => {
        setLimit(data)
        setError(null)
      })
      .catch((e: unknown) => {
        if (!isAbort(e)) setError(errorText(e))
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [attempt])

  const retry = () => {
    setLoading(true)
    setError(null)
    setAttempt((value) => value + 1)
  }

  const applyCode = async (event: FormEvent) => {
    event.preventDefault()
    const normalized = normalizeNumericCode(code, 'partner')
    if (normalized === null || codeBusy) return
    setCodeBusy(true)
    setCodeError(null)
    try {
      setPartner(await attachPartnerCode(normalized))
    } catch (e) {
      setCodeError(codeErrorText(codeErrorOf(e)))
    } finally {
      setCodeBusy(false)
    }
  }

  // The base decides the starting step; the user's own choice (when made) wins.
  const suggested = limit === null ? null : stepForClients(limit.active)
  const suggestedPosition = limit === null ? null : suggested === null ? POSITIONS.length - 1 : TARIFF_GRID.indexOf(suggested)
  const position = chosen ?? suggestedPosition
  const normalizedCode = normalizeNumericCode(code, 'partner')
  const onRequest = position === POSITIONS.length - 1
  const step = !onRequest && position !== null ? TARIFF_GRID[position] : null
  const hasPartnerDiscount = partner !== null
  const price = step === null ? null : discountedPrice(step.monthlyPrice, hasPartnerDiscount)
  const active = limit?.active ?? 0
  const cap = limit?.limit ?? DEFAULT_CLIENT_LIMIT
  // Progress over the chosen step's limit, capped to 100%: the bar stays inside the card.
  const chosenLimit = step?.limit ?? TARIFF_GRID[TARIFF_GRID.length - 1].limit
  const progress = Math.min(100, Math.round((active / chosenLimit) * 100))

  return (
    <>
      <PageHeader title="Тарифы" />

      {loading && (
        <div className="ui-card-stack">
          <Caption>Загрузка…</Caption>
        </div>
      )}

      {!loading && error !== null && <ErrorBanner message={error} onRetry={retry} />}

      {!loading && error === null && limit !== null && (
        <>
          <Section header="Активная база">
            <div className="ui-card">
              <div className="ui-row">
                <span className="ui-card-value">
                  {active} из {cap} активных клиентов
                </span>
                {limit.limit_reached && <span className="ui-badge ui-badge-danger">Лимит</span>}
                {!limit.limit_reached && limit.limit_warning && <span className="ui-badge ui-badge-warn">Почти лимит</span>}
              </div>
              <div className="ui-progress" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress}>
                <div className="ui-progress-fill" style={{ width: `${progress}%` }} />
              </div>
              {limit.sleeping > 0 && (
                <Caption>Спящих клиентов (90+ дней без активности): {limit.sleeping}. Они не считаются в лимит и не удаляются.</Caption>
              )}
              {limit.limit_reached && (
                <Caption style={{ color: 'var(--ui-danger)' }}>
                  Лимит достигнут: новые массовые рассылки и коды заблокированы. Выберите ступень ниже.
                </Caption>
              )}
            </div>
          </Section>

          <Section header="Ступень">
            <div className="ui-card">
              <div className="ui-row">
                <span className="ui-card-label">Клиентов в базе</span>
                <span className="ui-row-value">{POSITIONS[position ?? 0]}</span>
              </div>
              <input
                type="range"
                className="ui-slider"
                min={0}
                max={POSITIONS.length - 1}
                step={1}
                value={position ?? 0}
                aria-label="Ступень тарифа"
                onChange={(e) => setChosen(Number(e.target.value))}
              />
              <div className="ui-slider-labels">
                {POSITIONS.map((label) => (
                  <span key={label}>{label}</span>
                ))}
              </div>
            </div>
          </Section>

          <Section header="Стоимость">
            <div className="ui-card">
              {onRequest ? (
                <>
                  <span className="ui-card-value">По запросу</span>
                  <Caption>База больше 5000 клиентов: условия обсудим индивидуально.</Caption>
                  <Button size="m" mode="bezeled" stretched onClick={() => window.open(SUPPORT_URL, '_blank')}>
                    Связаться с поддержкой
                  </Button>
                </>
              ) : (
                <>
                  <span className="ui-card-value">{price !== null ? formatRub(price) : '—'} / мес</span>
                  {hasPartnerDiscount && step !== null && (
                    <Caption>
                      Скидка {PARTNER_DISCOUNT_PERCENT}% на {PARTNER_DISCOUNT_MONTHS} мес. по коду партнёра: было {formatRub(step.monthlyPrice)}
                    </Caption>
                  )}
                  <Caption>Безлимитные рассылки в рамках технических лимитов против спама.</Caption>
                  <Button size="m" stretched disabled title={PAYMENT_STUB}>
                    Оплатить
                  </Button>
                  <Caption>{PAYMENT_STUB}</Caption>
                </>
              )}
            </div>
          </Section>

          <Section header="Партнёрская скидка">
            {partner !== null ? (
              <div className="ui-card">
                <span className="ui-badge ui-badge-part">PART</span>
                <Caption>
                  {partner.partner_display} применён: скидка {PARTNER_DISCOUNT_PERCENT}% на {PARTNER_DISCOUNT_MONTHS} мес.
                </Caption>
              </div>
            ) : (
              <form onSubmit={applyCode} noValidate className="ui-card">
                <div className="ui-row">
                  <span className="ui-badge ui-badge-part">PART</span>
                  <Caption>4 цифры кода партнёра дают скидку {PARTNER_DISCOUNT_PERCENT}% на {PARTNER_DISCOUNT_MONTHS} мес.</Caption>
                </div>
                <Input
                  header="Код партнёра"
                  placeholder="1234"
                  value={code}
                  inputMode="numeric"
                  maxLength={NUMERIC_CODE_LENGTH}
                  autoComplete="off"
                  disabled={codeBusy}
                  onChange={(e) => {
                    setCode(sanitizeTyping(e.target.value, 'partner'))
                    setCodeError(null)
                  }}
                />
                {normalizedCode !== null && <Caption>Код: {displayCode(normalizedCode, 'partner')}</Caption>}
                {codeError !== null && <Caption role="alert" style={{ color: 'var(--ui-danger)' }}>{codeError}</Caption>}
                <Button type="submit" size="m" stretched disabled={codeBusy || normalizedCode === null}>
                  Применить код
                </Button>
              </form>
            )}
          </Section>
        </>
      )}
    </>
  )
}
