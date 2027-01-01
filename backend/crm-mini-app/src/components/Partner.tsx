import { useEffect, useState } from 'react'
import { Button, Caption, List, Section, Text } from '@telegram-apps/telegram-ui'
import { errorText, isAbort } from '../lib/api'
import { fetchPartnerStats, fetchPartnerTransactions, formatMoney, type PartnerStats, type PartnerTransaction } from '../lib/partner'
import { ErrorBanner } from './ErrorBanner'
import { PageHeader } from './PageHeader'

const PAGE_SIZE = 20
const dateFormat = new Intl.DateTimeFormat('ru-RU', { timeZone: 'UTC' })

function formatDate(iso: string | null): string {
  if (iso === null) return '—'
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? '—' : dateFormat.format(date)
}

// One metric block: the label and its value on their own lines, never joined into one sentence.
function MetricRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="ui-row">
      <span className="ui-card-label">{label}</span>
      <span className="ui-row-value">{value}</span>
    </div>
  )
}

// Partner dashboard: what the partner has earned, what is still to be paid out, and the commission transactions.
export function Partner() {
  const [stats, setStats] = useState<PartnerStats | null>(null)
  const [items, setItems] = useState<PartnerTransaction[]>([])
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  // Bumped by "Повторить": a new attempt number re-runs the requests.
  const [attempt, setAttempt] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // The figures load once per attempt: a page change does not request them again.
  useEffect(() => {
    const controller = new AbortController()
    fetchPartnerStats(controller.signal)
      .then((figures) => setStats(figures))
      .catch((e: unknown) => {
        if (!isAbort(e)) setError(errorText(e))
      })
    return () => controller.abort()
  }, [attempt])

  // The transactions of the current page.
  useEffect(() => {
    const controller = new AbortController()
    fetchPartnerTransactions(PAGE_SIZE, offset, controller.signal)
      .then((page) => {
        setItems(page.items)
        setTotal(page.total)
        setError(null)
      })
      .catch((e: unknown) => {
        if (!isAbort(e)) setError(errorText(e))
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [offset, attempt])

  // Changing the page clears the old error, so a failure on one page never sticks to the next.
  const goTo = (nextOffset: number) => {
    setLoading(true)
    setError(null)
    setOffset(Math.max(0, nextOffset))
  }

  const retry = () => {
    setLoading(true)
    setError(null)
    setAttempt((value) => value + 1)
  }

  const hasPrev = offset > 0
  const hasNext = offset + PAGE_SIZE < total

  return (
    <List>
      <PageHeader title="Партнерам" />

      {loading && stats === null && (
        <div style={{ padding: '8px 16px' }}>
          <Caption>Загрузка…</Caption>
        </div>
      )}

      {!loading && error !== null && <ErrorBanner message={error} onRetry={retry} />}

      {stats !== null && (
        <Section header="Статистика">
          <div className="ui-card">
            <span className="ui-card-label">Заработано всего</span>
            <span className="ui-card-value">{formatMoney(stats.total_earned)}</span>
          </div>
          <div className="ui-card">
            <span className="ui-card-label">К выплате в этом месяце</span>
            <span className="ui-card-value">{formatMoney(stats.pending_payout)}</span>
          </div>
          <div className="ui-card">
            <MetricRow label="Привлечено клиентов" value={String(stats.total_referred_clients)} />
            <MetricRow label="Ваша ставка" value={`${stats.my_rate}%`} />
          </div>
        </Section>
      )}

      {stats !== null && (
        <Section header="Начисления">
          {loading ? (
            <div style={{ padding: '8px 16px' }}>
              <Caption>Загрузка…</Caption>
            </div>
          ) : items.length === 0 ? (
            <div style={{ padding: '8px 16px' }}>
              <Caption>Начислений пока нет</Caption>
            </div>
          ) : (
            items.map((tx) => (
              <div key={tx.invoice_id} className="ui-card">
                <Text weight="2">{tx.client_name}</Text>
                <Caption>
                  {formatDate(tx.paid_at)} · оплата {formatMoney(tx.sale_amount)} · комиссия {formatMoney(tx.commission_amount)}
                </Caption>
              </div>
            ))
          )}
        </Section>
      )}

      <div style={{ display: 'flex', alignItems: 'center', gap: 12, padding: 16 }}>
        <Button mode="bezeled" size="m" stretched disabled={loading || !hasPrev} onClick={() => goTo(offset - PAGE_SIZE)}>
          Назад
        </Button>
        <Button mode="bezeled" size="m" stretched disabled={loading || !hasNext} onClick={() => goTo(offset + PAGE_SIZE)}>
          Вперёд
        </Button>
      </div>
      <div className="ui-tabbar-spacer" />
    </List>
  )
}
