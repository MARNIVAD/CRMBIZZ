import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Button, Caption, Card, Input, Modal, Section, SegmentedControl, Text, Title } from '@telegram-apps/telegram-ui'
import { ApiError, errorText, isAbort } from '../lib/api'
import {
  createPayout,
  fetchAdminOverview,
  fetchBusinesses,
  fetchResellers,
  formatMoney,
  type AdminBusiness,
  type AdminOverview,
  type ResellerRow,
  type SubscriptionStatus,
} from '../lib/admin'

type Tab = 'overview' | 'resellers'

const cardStyle = { padding: 16, margin: '8px 16px' } as const
const gridStyle = { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, padding: '8px 16px' } as const
const cellTitleStyle = { fontSize: 12, opacity: 0.7 } as const
const bigNumberStyle = { fontSize: 22, fontWeight: 600 } as const
const tableStyle = { width: '100%', borderCollapse: 'collapse', fontSize: 13 } as const
const thStyle = { textAlign: 'left', padding: '6px 4px', opacity: 0.7, fontWeight: 500 } as const
const tdStyle = { padding: '8px 4px', borderTop: '1px solid var(--tgui--divider)' } as const

// Grey bars while a list loads.
function Skeleton({ rows }: { rows: number }) {
  return (
    <div style={{ padding: '8px 16px', display: 'grid', gap: 10 }} aria-label="Загрузка">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} style={{ height: 64, borderRadius: 12, background: 'var(--tgui--divider)', opacity: 0.6 }} />
      ))}
    </div>
  )
}

// Network or server error with a retry button.
function ErrorBlock({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <Card style={cardStyle}>
      <Text>Не удалось загрузить данные: {message}</Text>
      <div style={{ marginTop: 12 }}>
        <Button size="s" onClick={onRetry}>
          Повторить
        </Button>
      </div>
    </Card>
  )
}

// Short Telegram id for tables: 123456789 -> 123…789 (the full id is one tap away in the API).
function shortTelegramId(id: number): string {
  const text = String(id)
  return text.length <= 6 ? text : `${text.slice(0, 3)}…${text.slice(-3)}`
}

const SUBSCRIPTION_BADGE: Record<SubscriptionStatus, { label: string; color: string }> = {
  active: { label: 'Активна', color: '#2e7d32' },
  expired: { label: 'Истекла', color: '#b26a00' },
  none: { label: 'Нет', color: '#757575' },
}

const FILTERS: { value: SubscriptionStatus | null; label: string }[] = [
  { value: null, label: 'Все' },
  { value: 'active', label: 'Активные' },
  { value: 'expired', label: 'Истекшие' },
  { value: 'none', label: 'Без подписки' },
]

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('ru-RU')
}

// Every business with its subscription, filterable by status. Opened from the "Всего бизнесов" card.
function BusinessesModal({ total, onClose }: { total: number; onClose: () => void }) {
  const [filter, setFilter] = useState<SubscriptionStatus | null>(null)
  const [rows, setRows] = useState<AdminBusiness[] | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback((status: SubscriptionStatus | null, signal?: AbortSignal) => {
    return fetchBusinesses(status, signal)
      .then((list) => {
        setRows(list)
        setError(null)
      })
      .catch((e: unknown) => {
        if (!isAbort(e)) setError(errorText(e))
      })
      .finally(() => {
        if (!signal?.aborted) setLoading(false)
      })
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    void load(filter, controller.signal)
    return () => controller.abort()
    // The filter change is the only trigger; `load` is stable.
  }, [filter, load])

  const pickFilter = (value: SubscriptionStatus | null) => {
    if (value === filter) return
    setLoading(true)
    setFilter(value)
  }

  const retry = () => {
    setLoading(true)
    void load(filter).finally(() => setLoading(false))
  }

  return (
    <Modal open onOpenChange={(open) => !open && onClose()}>
      <div style={{ padding: '16px 16px 16px', display: 'grid', gap: 12 }}>
        <Title level="2">Все бизнесы ({total})</Title>
        <SegmentedControl>
          {FILTERS.map((f) => (
            <SegmentedControl.Item key={f.label} selected={filter === f.value} onClick={() => pickFilter(f.value)}>
              {f.label}
            </SegmentedControl.Item>
          ))}
        </SegmentedControl>

        {loading && rows === null && <Skeleton rows={4} />}
        {error !== null && rows === null && <ErrorBlock message={error} onRetry={retry} />}
        {rows !== null && rows.length === 0 && (
          <Card style={cardStyle}>
            <Text>Бизнесов пока нет</Text>
          </Card>
        )}
        {rows !== null && rows.length > 0 && (
          <div style={{ overflowX: 'auto' }}>
            <table style={tableStyle}>
              <thead>
                <tr>
                  <th style={thStyle}>Бизнес</th>
                  <th style={thStyle}>Telegram ID</th>
                  <th style={thStyle}>Подписка</th>
                  <th style={thStyle}>Месяцев</th>
                  <th style={thStyle}>Последняя оплата</th>
                  <th style={thStyle}>Оплачено</th>
                  <th style={thStyle}>Ресейлер</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((b) => {
                  const badge = SUBSCRIPTION_BADGE[b.subscription_status]
                  return (
                    <tr key={b.id}>
                      <td style={tdStyle}>{b.name}</td>
                      <td style={tdStyle}>{shortTelegramId(b.telegram_id)}</td>
                      <td style={tdStyle}>
                        <span style={{ color: badge.color, fontWeight: 600, whiteSpace: 'nowrap' }}>{badge.label}</span>
                      </td>
                      <td style={tdStyle}>{b.subscription_months}</td>
                      <td style={tdStyle}>{b.last_payment_date === null ? 'Никогда' : formatDate(b.last_payment_date)}</td>
                      <td style={tdStyle}>{formatMoney(b.total_paid)}</td>
                      <td style={tdStyle}>{b.is_reseller ? 'Да' : 'Нет'}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
        {loading && rows !== null && <Caption>Обновляем список…</Caption>}

        <Button stretched mode="gray" onClick={onClose}>
          Закрыть
        </Button>
      </div>
    </Modal>
  )
}

// Four totals of the platform.
function OverviewTab() {
  const [showBusinesses, setShowBusinesses] = useState(false)
  const [data, setData] = useState<AdminOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback((signal?: AbortSignal) => {
    return fetchAdminOverview(signal)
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

  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal)
    return () => controller.abort()
  }, [load])

  if (loading && data === null) return <Skeleton rows={2} />
  if (error !== null && data === null) return <ErrorBlock message={error} onRetry={() => { setLoading(true); void load().finally(() => setLoading(false)) }} />
  if (data === null) return null

  const items = [
    { label: 'Всего бизнесов', value: String(data.total_businesses) },
    { label: 'Всего ресейлеров', value: String(data.total_resellers) },
    { label: 'Общая выручка', value: formatMoney(data.total_revenue) },
    { label: 'Ожидают выплаты', value: formatMoney(data.pending_payouts) },
  ]
  return (
    <div style={gridStyle}>
      {items.map((item) =>
        item.label === 'Всего бизнесов' ? (
          <button
            key={item.label}
            type="button"
            onClick={() => setShowBusinesses(true)}
            style={{ all: 'unset', cursor: 'pointer', display: 'block' }}
          >
            <Card style={{ padding: 12 }}>
              <div style={cellTitleStyle}>{item.label} ›</div>
              <div style={bigNumberStyle}>{item.value}</div>
            </Card>
          </button>
        ) : (
          <Card key={item.label} style={{ padding: 12 }}>
            <div style={cellTitleStyle}>{item.label}</div>
            <div style={bigNumberStyle}>{item.value}</div>
          </Card>
        ),
      )}
      {showBusinesses && <BusinessesModal total={data.total_businesses} onClose={() => setShowBusinesses(false)} />}
    </div>
  )
}

// One reseller's payout form, in a modal. The amount must be positive; the server enforces the balance.
function PayoutModal({
  reseller,
  onClose,
  onPaid,
}: {
  reseller: ResellerRow
  onClose: () => void
  onPaid: (newBalance: number) => void
}) {
  const [amount, setAmount] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const value = Number(amount.replace(',', '.'))
    if (!Number.isFinite(value) || value <= 0) {
      setError('Введите сумму больше нуля')
      return
    }
    setSubmitting(true)
    setError(null)
    createPayout(reseller.telegram_id, value)
      .then((result) => onPaid(result.new_balance))
      .catch((err: unknown) => {
        if (err instanceof ApiError && err.status === 422) {
          setError('Сумма больше доступного баланса')
        } else {
          setError(errorText(err))
        }
      })
      .finally(() => setSubmitting(false))
  }

  return (
    <Modal open onOpenChange={(open) => !open && onClose()}>
      <form onSubmit={submit} style={{ padding: 16, display: 'grid', gap: 12 }}>
        <Title level="2">Выплата: {reseller.business_name}</Title>
        <Caption>Доступно: {formatMoney(reseller.balance)}</Caption>
        <Input
          header="Сумма выплаты, ₽"
          inputMode="decimal"
          placeholder="0"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
        />
        {error !== null && <Caption style={{ color: 'var(--tgui--destructive_text_color)' }}>{error}</Caption>}
        <Button type="submit" stretched disabled={submitting}>
          {submitting ? 'Выплачиваем…' : 'Подтвердить выплату'}
        </Button>
      </form>
    </Modal>
  )
}

// Resellers with their referral figures and balance, each with a payout button.
function ResellersTab() {
  const [rows, setRows] = useState<ResellerRow[] | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [paying, setPaying] = useState<ResellerRow | null>(null)
  const [toast, setToast] = useState<string | null>(null)

  const load = useCallback((signal?: AbortSignal) => {
    return fetchResellers(signal)
      .then((list) => {
        setRows(list)
        setError(null)
      })
      .catch((e: unknown) => {
        if (!isAbort(e)) setError(errorText(e))
      })
      .finally(() => {
        if (!signal?.aborted) setLoading(false)
      })
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal)
    return () => controller.abort()
  }, [load])

  if (loading && rows === null) return <Skeleton rows={3} />
  if (error !== null && rows === null) return <ErrorBlock message={error} onRetry={() => { setLoading(true); void load().finally(() => setLoading(false)) }} />
  if (rows === null) return null

  return (
    <Section header="Ресейлеры">
      {toast !== null && (
        <Caption style={{ padding: '0 16px' }}>{toast}</Caption>
      )}
      {rows.length === 0 ? (
        <Card style={cardStyle}>
          <Text>Ресейлеров пока нет</Text>
        </Card>
      ) : (
        <div style={{ overflowX: 'auto', padding: '0 12px' }}>
          <table style={tableStyle}>
            <thead>
              <tr>
                <th style={thStyle}>Telegram ID</th>
                <th style={thStyle}>Бизнес</th>
                <th style={thStyle}>Промокод</th>
                <th style={thStyle}>Регистраций</th>
                <th style={thStyle}>Оплачено</th>
                <th style={thStyle}>Баланс</th>
                <th style={thStyle} />
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.telegram_id}>
                  <td style={tdStyle}>{r.telegram_id}</td>
                  <td style={tdStyle}>{r.business_name}</td>
                  <td style={tdStyle}>{r.referral_code}</td>
                  <td style={tdStyle}>{r.registrations}</td>
                  <td style={tdStyle}>{r.paid_subscriptions}</td>
                  <td style={tdStyle}>{formatMoney(r.balance)}</td>
                  <td style={tdStyle}>
                    <Button size="s" onClick={() => setPaying(r)}>
                      Выплатить
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {paying !== null && (
        <PayoutModal
          reseller={paying}
          onClose={() => setPaying(null)}
          onPaid={(newBalance) => {
            const id = paying.telegram_id
            setRows((prev) => prev?.map((r) => (r.telegram_id === id ? { ...r, balance: newBalance } : r)) ?? prev)
            setToast(`Выплата проведена, баланс: ${formatMoney(newBalance)}`)
            setPaying(null)
          }}
        />
      )}
    </Section>
  )
}

export function AdminPanel() {
  const [tab, setTab] = useState<Tab>('overview')
  return (
    <>
      <Title level="2" style={{ padding: '16px 16px 0' }}>
        Админка
      </Title>
      <div style={{ padding: '12px 16px' }}>
        <SegmentedControl>
          <SegmentedControl.Item selected={tab === 'overview'} onClick={() => setTab('overview')}>
            Обзор
          </SegmentedControl.Item>
          <SegmentedControl.Item selected={tab === 'resellers'} onClick={() => setTab('resellers')}>
            Ресейлеры
          </SegmentedControl.Item>
        </SegmentedControl>
      </div>
      {tab === 'overview' ? <OverviewTab /> : <ResellersTab />}
    </>
  )
}
