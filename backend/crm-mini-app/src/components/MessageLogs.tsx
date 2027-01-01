import { useCallback, useEffect, useState } from 'react'
import { Caption, List, Section, Select } from '@telegram-apps/telegram-ui'
import { ErrorBanner } from './ErrorBanner'
import { PageHeader } from './PageHeader'
import { errorText, isAbort } from '../lib/api'
import { cellStyle, headStyle } from '../lib/tableStyles'
import {
  DELIVERY_STATUS,
  PROMO_FILTER_OPTIONS,
  STATUS_FILTER_OPTIONS,
  fetchMessageLogs,
  formatSentAt,
  redeemLabel,
  type MessageLogEntry,
  type PromoFilterValue,
  type StatusFilterValue,
} from '../lib/messageLogs'

const note = { padding: '8px 16px' } as const

// Shown while loading: grey bars where the rows will be (no extra dependency).
function Skeleton() {
  return (
    <div style={{ padding: '8px 16px', display: 'grid', gap: 8 }} aria-label="Загрузка">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} style={{ height: 18, borderRadius: 6, background: 'var(--tgui--divider)', opacity: 0.6 }} />
      ))}
    </div>
  )
}

export function MessageLogs() {
  const [entries, setEntries] = useState<MessageLogEntry[] | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<StatusFilterValue>('all')
  const [promo, setPromo] = useState<PromoFilterValue>('all')

  // Fetches the list for the given filters. Only the effect calls it, so a stale answer is dropped via abort.
  const fetchFor = useCallback((nextStatus: StatusFilterValue, nextPromo: PromoFilterValue, signal: AbortSignal) => {
    fetchMessageLogs(nextStatus, nextPromo, signal)
      .then((data) => {
        setEntries(data)
        setError(null)
      })
      .catch((e: unknown) => {
        if (!isAbort(e)) setError(errorText(e))
      })
      .finally(() => {
        if (!signal.aborted) setLoading(false)
      })
  }, [])

  // The loading flag starts true; filter changes and retries set it in their own handlers, not in the effect.
  useEffect(() => {
    const controller = new AbortController()
    fetchFor(status, promo, controller.signal)
    return () => controller.abort()
  }, [fetchFor, status, promo])

  const changeStatus = (value: StatusFilterValue) => {
    setLoading(true)
    setError(null)
    setStatus(value)
  }

  const changePromo = (value: PromoFilterValue) => {
    setLoading(true)
    setError(null)
    setPromo(value)
  }

  const retry = () => {
    setLoading(true)
    setError(null)
    // Re-running the effect is not possible without changing a dependency, so refetch directly.
    const controller = new AbortController()
    fetchFor(status, promo, controller.signal)
  }

  return (
    <List>
      <PageHeader title="Журнал" />

      <Section header="Фильтры">
        <Select header="Статус" value={status} onChange={(e) => changeStatus(e.target.value as StatusFilterValue)}>
          {STATUS_FILTER_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </Select>
        <Select header="Промокод" value={promo} onChange={(e) => changePromo(e.target.value as PromoFilterValue)}>
          {PROMO_FILTER_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </Select>
      </Section>

      {loading && <Skeleton />}

      {!loading && error !== null && <ErrorBanner message={error} onRetry={retry} />}

      {!loading && error === null && entries !== null && entries.length === 0 && (
        <div style={note}>
          <Caption>Сообщений пока нет</Caption>
        </div>
      )}

      {!loading && error === null && entries !== null && entries.length > 0 && (
        <div style={{ overflowX: 'auto', padding: '0 16px 16px' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 14 }}>
            <thead>
              <tr>
                <th style={headStyle}>Дата</th>
                <th style={headStyle}>Клиент</th>
                <th style={headStyle}>Статус</th>
                <th style={headStyle}>Промокод</th>
                <th style={headStyle}>Погашен</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => (
                <tr key={entry.id}>
                  <td style={cellStyle}>{formatSentAt(entry.sent_at)}</td>
                  <td style={cellStyle}>{entry.client_name ?? '—'}</td>
                  <td style={{ ...cellStyle, color: DELIVERY_STATUS[entry.status].color, fontWeight: 600 }}>
                    {DELIVERY_STATUS[entry.status].label}
                  </td>
                  <td style={{ ...cellStyle, fontFamily: 'monospace' }}>{entry.promo_code ?? '—'}</td>
                  <td style={cellStyle}>{redeemLabel(entry)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="ui-tabbar-spacer" />
    </List>
  )
}
