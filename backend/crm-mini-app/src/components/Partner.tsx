import { useEffect, useState } from 'react'
import { Button, Caption, Card, List, Section, Text, Title } from '@telegram-apps/telegram-ui'
import { errorText, isAbort } from '../lib/api'
import { navigate } from '../lib/router'
import { fetchPartnerStats, fetchPartnerTransactions, formatMoney, type PartnerStats, type PartnerTransaction } from '../lib/partner'

const PAGE_SIZE = 20
const cardStyle = { padding: 16, margin: '8px 16px' } as const
const dateFormat = new Intl.DateTimeFormat('ru-RU', { timeZone: 'UTC' })

function formatDate(iso: string | null): string {
  if (iso === null) return '—'
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? '—' : dateFormat.format(date)
}

// Partner dashboard: what the partner has earned, what is still to be paid out, and the commission transactions.
export function Partner() {
  const [stats, setStats] = useState<PartnerStats | null>(null)
  const [items, setItems] = useState<PartnerTransaction[]>([])
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // The stats and the first page load together; a page change reloads only the list.
  useEffect(() => {
    const controller = new AbortController()
    Promise.all([fetchPartnerStats(controller.signal), fetchPartnerTransactions(PAGE_SIZE, 0, controller.signal)])
      .then(([figures, page]) => {
        setStats(figures)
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
  }, [])

  const goTo = (nextOffset: number) => {
    setLoading(true)
    setError(null)
    setOffset(Math.max(0, nextOffset))
    fetchPartnerTransactions(PAGE_SIZE, Math.max(0, nextOffset))
      .then((page) => {
        setItems(page.items)
        setTotal(page.total)
      })
      .catch((e: unknown) => setError(errorText(e)))
      .finally(() => setLoading(false))
  }

  const hasPrev = offset > 0
  const hasNext = offset + PAGE_SIZE < total

  return (
    <List>
      <div style={{ padding: '24px 16px 8px' }}>
        <Button size="s" mode="plain" onClick={() => navigate('/')}>
          ← На главную
        </Button>
        <Title level="1" weight="1">
          Партнерам
        </Title>
      </div>

      {loading && stats === null && (
        <div style={{ padding: '8px 16px' }}>
          <Caption>Загрузка…</Caption>
        </div>
      )}

      {error !== null && (
        <div style={{ padding: '8px 16px' }}>
          <Caption style={{ color: 'red' }}>{error}</Caption>
        </div>
      )}

      {stats !== null && (
        <Section header="Статистика">
          <Card style={cardStyle}>
            <Text>Заработано всего</Text>
            <Title level="2" weight="1">
              {formatMoney(stats.total_earned)}
            </Title>
          </Card>
          <Card style={cardStyle}>
            <Text>К выплате в этом месяце</Text>
            <Title level="2" weight="1">
              {formatMoney(stats.pending_payout)}
            </Title>
          </Card>
          <Card style={cardStyle}>
            <Text>Привлечено клиентов: {stats.total_referred_clients}</Text>
            <Text>Ваша ставка: {stats.my_rate}%</Text>
          </Card>
        </Section>
      )}

      {stats !== null && (
        <Section header="Начисления">
          {items.length === 0 ? (
            <div style={{ padding: '8px 16px' }}>
              <Caption>Начислений пока нет</Caption>
            </div>
          ) : (
            items.map((tx) => (
              <div key={tx.invoice_id} style={{ padding: '10px 16px', borderBottom: '1px solid var(--tgui--divider)' }}>
                <Text weight="2">{tx.client_name}</Text>
                <div>
                  <Caption>
                    {formatDate(tx.paid_at)} · оплата {formatMoney(tx.sale_amount)} · ваша комиссия{' '}
                    {formatMoney(tx.commission_amount)}
                  </Caption>
                </div>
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
    </List>
  )
}
