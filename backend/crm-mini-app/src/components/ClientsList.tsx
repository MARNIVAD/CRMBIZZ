import { useEffect, useState } from 'react'
import { Button, Caption, Cell, List, Section, Text } from '@telegram-apps/telegram-ui'
import { authHeaders, downloadCsv } from '../lib/api'
import { API_BASE } from '../lib/config'
import { navigate } from '../lib/router'
import { SubscriptionExpiredModal } from './SubscriptionExpiredModal'
import { ErrorBanner } from './ErrorBanner'
import { PageHeader } from './PageHeader'
import { isSubscriptionExpired } from '../lib/subscription'

// Same shape as the backend's GET /api/v1/clients (only the fields shown here).
type ClientStatus = 'active' | 'churned' | 'vip'

interface Client {
  id: string
  first_name: string
  last_name: string | null
  phone: string | null
  last_visit: string | null // YYYY-MM-DD
  status: ClientStatus
}

interface ClientsPage {
  items: Client[]
  total: number
  limit: number
  offset: number
}

const PAGE_SIZE = 20
const LOAD_ERROR = 'Ошибка загрузки'

const STATUS_BADGES: Record<ClientStatus, { label: string; color: string }> = {
  active: { label: 'Активный', color: '#34c759' },
  churned: { label: 'Ушёл', color: '#ff3b30' },
  vip: { label: 'VIP', color: '#007aff' },
}

const dateFormat = new Intl.DateTimeFormat('ru-RU', { timeZone: 'UTC' })
const EXPORT_ERROR = 'Ошибка экспорта'

function clientsUrl(offset: number): string {
  return `${API_BASE}/clients?limit=${PAGE_SIZE}&offset=${offset}`
}

// Local calendar date as YYYY-MM-DD, for the export file name.
function todayIso(): string {
  const now = new Date()
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

function fullName(client: Client): string {
  return [client.first_name, client.last_name].filter(Boolean).join(' ')
}

function formatDate(isoDate: string): string {
  const date = new Date(isoDate)
  return Number.isNaN(date.getTime()) ? isoDate : dateFormat.format(date)
}

// "phone, last visit" - either part may be missing.
function subtitle(client: Client): string | undefined {
  const parts = [client.phone, client.last_visit ? formatDate(client.last_visit) : null].filter(Boolean)
  return parts.length > 0 ? parts.join(', ') : undefined
}

function StatusBadge({ status }: { status: ClientStatus }) {
  const badge = STATUS_BADGES[status] ?? { label: status, color: 'inherit' }
  return (
    <Text weight="2" style={{ color: badge.color }}>
      {badge.label}
    </Text>
  )
}

export function ClientsList() {
  const [page, setPage] = useState<ClientsPage | null>(null)
  const [offset, setOffset] = useState(0)
  // Bumped by "Повторить": a new attempt number re-runs the request for the current page.
  const [attempt, setAttempt] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)
  const [expired, setExpired] = useState(false)

  useEffect(() => {
    // Aborting on cleanup drops the answer of a superseded page (fast clicks, StrictMode's second run, unmount).
    const controller = new AbortController()

    fetch(clientsUrl(offset), {
      headers: { Accept: 'application/json', ...authHeaders() },
      signal: controller.signal,
    })
      .then(async (res) => {
        if (!res.ok) {
          setError(LOAD_ERROR)
          return
        }
        setError(null)
        setPage((await res.json()) as ClientsPage)
      })
      .catch(() => {
        // Network failure, CORS rejection or a body that is not valid JSON.
        if (!controller.signal.aborted) setError(LOAD_ERROR)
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

  const total = page?.total ?? 0
  const hasPrev = offset > 0
  const hasNext = offset + PAGE_SIZE < total

  // Exports all clients of the business (not only the current page). The file is fetched with the auth headers.
  const exportClients = async () => {
    setExporting(true)
    setExportError(null)
    try {
      await downloadCsv('/clients/export', `clients_${todayIso()}.csv`)
    } catch (e) {
      if (isSubscriptionExpired(e)) setExpired(true)
      else setExportError(EXPORT_ERROR)
    } finally {
      setExporting(false)
    }
  }

  return (
    <List>
      <SubscriptionExpiredModal open={expired} onClose={() => setExpired(false)} />
      <PageHeader title="Клиенты" backHome={false} />

      <div style={{ padding: '0 16px 8px', display: 'grid', gap: 8 }}>
        <Button mode="bezeled" size="m" stretched disabled={exporting} onClick={() => void exportClients()}>
          {exporting ? 'Экспорт…' : 'Экспорт CSV'}
        </Button>
        {exportError !== null && <ErrorBanner message={exportError} onRetry={() => void exportClients()} />}
      </div>

      {loading && (
        <div className="px-4 pt-2">
          <Caption>Загрузка…</Caption>
        </div>
      )}

      {!loading && error !== null && <ErrorBanner message={error} onRetry={retry} />}

      {!loading && error === null && page !== null && page.items.length === 0 && (
        <div style={{ textAlign: 'center', padding: '32px 24px', display: 'grid', justifyItems: 'center', gap: 12 }}>
          <div aria-hidden="true" style={{ fontSize: 56, lineHeight: 1 }}>
            👥
          </div>
          <Text weight="2">У вас пока нет клиентов. Добавьте первого!</Text>
          <Button size="m" onClick={() => navigate('/clients/new')}>
            Добавить клиента
          </Button>
        </div>
      )}

      {!loading && error === null && page !== null && page.items.length > 0 && (
        <Section header="Список клиентов" footer={`${offset + 1}–${offset + page.items.length} из ${page.total}`}>
          {page.items.map((client) => (
            <Cell key={client.id} subtitle={subtitle(client)} after={<StatusBadge status={client.status} />}>
              {fullName(client)}
            </Cell>
          ))}
        </Section>
      )}

      <div style={{ display: 'flex', gap: 12, padding: 16 }}>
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
