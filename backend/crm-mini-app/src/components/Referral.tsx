import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Button, Caption, Card, Input, List, Section, Text, Title } from '@telegram-apps/telegram-ui'
import { ApiError, errorText, isAbort } from '../lib/api'
import { navigate } from '../lib/router'
import {
  CLAIM_CODE_PATTERN,
  claimReferralCode,
  copyToClipboard,
  fetchReferralOverview,
  formatRubles,
  normalizeClaimCode,
  type ReferralOverview,
} from '../lib/referral'

// Shown under the claim input for the two business errors of PATCH /referrals/me.
function claimErrorText(e: unknown): string {
  if (e instanceof ApiError && e.status === 409) {
    return e.message.includes('уже задан') ? 'Промокод уже задан' : 'Этот промокод уже занят'
  }
  if (e instanceof ApiError && e.status === 400) return 'Промокод уже задан'
  if (e instanceof ApiError && e.status === 422) {
    return 'Промокод: только латинские буквы A-Z и цифры 0-9, от 3 до 20 символов'
  }
  return errorText(e)
}

const cardStyle = { padding: 16, margin: '8px 16px' } as const
const TOAST_MS = 1800

// Grey bars shown while the overview loads.
function Skeleton() {
  return (
    <div style={{ padding: '8px 16px', display: 'grid', gap: 10 }} aria-label="Загрузка">
      {[0, 1, 2].map((i) => (
        <div key={i} style={{ height: 72, borderRadius: 12, background: 'var(--tgui--divider)', opacity: 0.6 }} />
      ))}
    </div>
  )
}

export function Referral() {
  const [data, setData] = useState<ReferralOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)
  const [claimCode, setClaimCode] = useState('')
  const [claiming, setClaiming] = useState(false)
  const [claimError, setClaimError] = useState<string | null>(null)

  const load = useCallback((signal?: AbortSignal) => {
    return fetchReferralOverview(signal)
      .then((overview) => {
        setData(overview)
        setError(null)
      })
      .catch((e: unknown) => {
        if (!isAbort(e)) setError(errorText(e))
      })
      .finally(() => {
        if (!signal?.aborted) setLoading(false)
      })
  }, [])

  // The first load runs from the effect; "Повторить" refetches directly (no setState inside the effect).
  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal)
    return () => controller.abort()
  }, [load])

  // Hides the "Скопировано" note after a moment.
  useEffect(() => {
    if (toast === null) return
    const timer = window.setTimeout(() => setToast(null), TOAST_MS)
    return () => window.clearTimeout(timer)
  }, [toast])

  const retry = () => {
    setLoading(true)
    setError(null)
    void load()
  }

  // Claims the code. On success the server's answer (has_custom_code=true) switches the screen to view mode.
  const claim = async (event: FormEvent) => {
    event.preventDefault()
    const code = normalizeClaimCode(claimCode)
    if (claiming || !CLAIM_CODE_PATTERN.test(code)) return
    setClaiming(true)
    setClaimError(null)
    try {
      const updated = await claimReferralCode(code)
      setData(updated)
      setClaimCode('')
    } catch (e) {
      setClaimError(claimErrorText(e))
    } finally {
      setClaiming(false)
    }
  }

  const copy = async () => {
    if (data === null) return
    const ok = await copyToClipboard(data.referral_code)
    setToast(ok ? 'Скопировано' : 'Не удалось скопировать')
  }

  return (
    <List>
      <div style={{ padding: '24px 16px 8px' }}>
        <Button size="s" mode="plain" onClick={() => navigate('/')}>
          ← На главную
        </Button>
        <Title level="1" weight="1">
          Рефералка
        </Title>
      </div>

      {loading && <Skeleton />}

      {!loading && error !== null && (
        <div style={{ padding: '8px 16px' }}>
          <Caption style={{ color: 'red' }}>{error}</Caption>{' '}
          <Button size="s" mode="plain" onClick={retry}>
            Повторить
          </Button>
        </div>
      )}

      {!loading && error === null && data !== null && !data.has_custom_code && (
        <Section header="Твой промокод">
          <Card style={cardStyle}>
            <form onSubmit={claim} noValidate style={{ display: 'grid', gap: 12 }}>
              <Input
                header="Придумайте свой промокод"
                placeholder="Например: MARNIVAD"
                value={claimCode}
                maxLength={20}
                disabled={claiming}
                autoComplete="off"
                autoCapitalize="characters"
                status={claimError !== null ? 'error' : 'default'}
                onChange={(e) => {
                  setClaimCode(normalizeClaimCode(e.target.value))
                  setClaimError(null)
                }}
              />
              {claimError !== null && (
                <Caption style={{ color: 'red' }}>{claimError}</Caption>
              )}
              <Button type="submit" size="m" stretched disabled={claiming || !CLAIM_CODE_PATTERN.test(normalizeClaimCode(claimCode))}>
                {claiming ? 'Сохранение...' : 'Занять промокод'}
              </Button>
              <Caption>Промокод задаётся один раз и потом не меняется.</Caption>
            </form>
          </Card>
        </Section>
      )}

      {!loading && error === null && data !== null && data.has_custom_code && (
        <Section header="Твой промокод">
          <Card style={cardStyle}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
              <Text weight="1" style={{ fontSize: 28, fontWeight: 700, letterSpacing: 2, fontFamily: 'monospace' }}>
                {data.referral_code}
              </Text>
              <Button size="s" mode="bezeled" onClick={copy}>
                Копировать
              </Button>
            </div>
          </Card>
        </Section>
      )}

      {/* Statistics and balance are shown in both modes: with zero referrals they read 0, never hidden. */}
      {!loading && error === null && data !== null && (
        <>
          <Section header="Статистика">
            <Card style={cardStyle}>
              <div style={{ display: 'grid', gap: 8 }}>
                <Text>Регистраций: {data.registrations}</Text>
                <Text>Оплачено подписок: {data.paid_subscriptions}</Text>
              </div>
            </Card>
          </Section>

          <Section header="Баланс">
            <Card style={cardStyle}>
              <div style={{ display: 'grid', gap: 12 }}>
                <Title level="2" weight="1">
                  {formatRubles(data.balance)}
                </Title>
                <Button size="m" stretched disabled>
                  Запросить выплату
                </Button>
              </div>
            </Card>
          </Section>
        </>
      )}

      {toast !== null && (
        <div
          role="status"
          style={{
            position: 'fixed',
            left: '50%',
            bottom: 24,
            transform: 'translateX(-50%)',
            padding: '10px 16px',
            borderRadius: 10,
            background: 'rgba(0, 0, 0, 0.8)',
            color: '#fff',
            fontSize: 14,
          }}
        >
          {toast}
        </div>
      )}
    </List>
  )
}
