import { useEffect, useState } from 'react'
import { Caption, Cell, List, Section, Text, Title } from '@telegram-apps/telegram-ui'
import { authHeaders } from '../lib/api'
import { PromoRedeem } from './PromoRedeem'
import { ErrorBanner } from './ErrorBanner'
import { API_BASE } from '../lib/config'

// Same shape as the backend's GET /api/v1/returns/stats (only the fields shown here).
interface ReturnsBySource {
  manual: number
  csv_upload: number
}

interface ReturnStats {
  total_revenue: number
  roi: number | null // null on the free tariff (no subscription cost)
  avg_check: number
  returns_by_source: ReturnsBySource
}

const STATS_URL = `${API_BASE}/returns/stats?period=30d`
const LOAD_ERROR = 'Ошибка загрузки'

const SOURCE_LABELS: Record<keyof ReturnsBySource, string> = {
  manual: 'Ручное подтверждение',
  csv_upload: 'Загрузка CSV',
}

const SOURCE_KEYS = Object.keys(SOURCE_LABELS) as (keyof ReturnsBySource)[]

const numberFormat = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 })

export function StatsDashboard() {
  const [stats, setStats] = useState<ReturnStats | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  // Bumped by "Повторить": a new attempt number runs the request again.
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    // Aborting on cleanup keeps StrictMode's double-invoked effect (and unmounting) from setting stale state.
    const controller = new AbortController()

    fetch(STATS_URL, {
      headers: { Accept: 'application/json', ...authHeaders() },
      signal: controller.signal,
    })
      .then(async (res) => {
        if (!res.ok) {
          setError(res.statusText || LOAD_ERROR)
          return
        }
        setError(null)
        setStats((await res.json()) as ReturnStats)
      })
      .catch(() => {
        // Network failure, CORS rejection or a body that is not valid JSON.
        if (!controller.signal.aborted) setError(LOAD_ERROR)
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

  if (loading) {
    return (
      <div className="px-4 pt-6">
        <Caption>Загрузка…</Caption>
      </div>
    )
  }

  if (error !== null) {
    return (
      <div className="px-4 pt-6">
        <ErrorBanner message={error} onRetry={retry} />
      </div>
    )
  }

  if (stats === null) return null

  const totalReturns = SOURCE_KEYS.reduce((sum, key) => sum + stats.returns_by_source[key], 0)

  return (
    <List>
      <div className="px-4 pt-6 pb-2">
        <Title level="1" weight="1">
          Статистика возвратов
        </Title>
        <div className="mt-1">
          <Caption>За последние 30 дней</Caption>
        </div>
      </div>

      <Section header="Итоги">
        <Cell subtitle="Выручка от вернувшихся клиентов" after={<Text weight="2">{numberFormat.format(stats.total_revenue)}</Text>}>
          Выручка
        </Cell>
        <Cell subtitle="Выручка / стоимость подписки" after={<Text weight="2">{stats.roi === null ? '—' : `×${numberFormat.format(stats.roi)}`}</Text>}>
          ROI
        </Cell>
        <Cell subtitle="Выручка на один возврат" after={<Text weight="2">{numberFormat.format(stats.avg_check)}</Text>}>
          Средний чек
        </Cell>
      </Section>

      <PromoRedeem />

      <Section header="Возвраты по источнику" footer={`Всего возвратов: ${totalReturns}`}>
        {SOURCE_KEYS.map((key) => {
          const count = stats.returns_by_source[key]
          const share = totalReturns > 0 ? Math.round((count / totalReturns) * 100) : 0
          return (
            <Cell key={key} subtitle={`${share}% от всех возвратов`} after={<Text weight="2">{count}</Text>}>
              {SOURCE_LABELS[key]}
            </Cell>
          )
        })}
      </Section>
    </List>
  )
}
