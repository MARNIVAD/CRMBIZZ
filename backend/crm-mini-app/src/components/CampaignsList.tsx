import { useCallback, useEffect, useMemo, useState } from 'react'
import { Button, Caption, List, Section, Select, Text, Title } from '@telegram-apps/telegram-ui'
import { apiRequest, errorText, isAbort, type Campaign, type CampaignSendResult } from '../lib/api'
import { STATUS_FILTERS, filterCampaigns, newestFirst, paginate, type StatusFilter } from '../lib/campaigns'
import { navigate } from '../lib/router'
import { SubscriptionExpiredModal } from './SubscriptionExpiredModal'
import { isSubscriptionExpired } from '../lib/subscription'
import { headStyle } from '../lib/tableStyles'
import { CampaignRow } from './CampaignRow'

const note = { padding: '8px 16px' } as const

export function CampaignsList() {
  const [campaigns, setCampaigns] = useState<Campaign[] | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [filter, setFilter] = useState<StatusFilter>('all')
  const [page, setPage] = useState(0)
  const [sendingId, setSendingId] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [expired, setExpired] = useState(false)

  // `loading` starts true, so the first load needs no setState in the effect; reloads set it in the callback.
  const load = useCallback((signal?: AbortSignal) => {
    apiRequest<Campaign[]>('/campaigns', { signal })
      .then((data) => {
        setCampaigns(newestFirst(data))
        setError(null)
      })
      .catch((e: unknown) => {
        if (!isAbort(e)) setError(errorText(e))
      })
      .finally(() => {
        if (!signal?.aborted) setLoading(false)
      })
  }, [])

  const reload = () => {
    setLoading(true)
    setError(null)
    load()
  }

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => controller.abort()
  }, [load])

  const filtered = useMemo(() => filterCampaigns(campaigns ?? [], filter), [campaigns, filter])
  const slice = paginate(filtered, page)

  const send = (campaign: Campaign) => {
    if (sendingId !== null) return
    if (!window.confirm(`Отправить кампанию «${campaign.name}»? Сообщения уйдут клиентам сегмента.`)) return
    setSendingId(campaign.id)
    setActionError(null)
    apiRequest<CampaignSendResult>(`/campaigns/${campaign.id}/send`, { method: 'POST' })
      .then(reload)
      .catch((e: unknown) => {
        if (isSubscriptionExpired(e)) setExpired(true)
        else setActionError(`Не удалось отправить «${campaign.name}»: ${errorText(e)}`)
      })
      .finally(() => setSendingId(null))
  }

  return (
    <List>
      <SubscriptionExpiredModal open={expired} onClose={() => setExpired(false)} />
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, padding: '24px 16px 8px' }}>
        <Title level="1" weight="1">
          Кампании
        </Title>
        <Button size="m" onClick={() => navigate('/campaigns/new')}>
          Создать кампанию
        </Button>
      </div>

      <Section header="Фильтр">
        <Select
          header="Статус"
          value={filter}
          onChange={(event) => {
            setFilter(event.target.value as StatusFilter)
            setPage(0)
          }}
        >
          {STATUS_FILTERS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </Select>
      </Section>

      {loading && (
        <div style={note}>
          <Caption>Загрузка…</Caption>
        </div>
      )}
      {!loading && error !== null && (
        <div style={note}>
          <Caption style={{ color: 'red' }}>{error}</Caption>{' '}
          <Button size="s" mode="plain" onClick={reload}>
            Повторить
          </Button>
        </div>
      )}
      {actionError !== null && (
        <div style={note}>
          <Caption style={{ color: 'red' }}>{actionError}</Caption>
        </div>
      )}
      {!loading && error === null && filtered.length === 0 && (
        <div style={note}>
          <Caption>{filter === 'all' ? 'Кампаний пока нет' : 'Нет кампаний с таким статусом'}</Caption>
        </div>
      )}

      {!loading && error === null && slice.items.length > 0 && (
        <div style={{ overflowX: 'auto', padding: '0 16px' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 14 }}>
            <thead>
              <tr>
                <th style={headStyle}>Название</th>
                <th style={headStyle}>Статус</th>
                <th style={headStyle}>Дата создания</th>
                <th style={headStyle}>Отправлено</th>
                <th style={headStyle}>Погашено</th>
                <th style={headStyle}>Действия</th>
              </tr>
            </thead>
            <tbody>
              {slice.items.map((campaign) => (
                <CampaignRow
                  key={campaign.id}
                  campaign={campaign}
                  sending={sendingId === campaign.id}
                  busy={sendingId !== null}
                  onSend={send}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div style={{ display: 'flex', alignItems: 'center', gap: 12, padding: 16 }}>
        <Button mode="bezeled" size="m" stretched disabled={loading || slice.page === 0} onClick={() => setPage(slice.page - 1)}>
          Назад
        </Button>
        <Text weight="2" style={{ whiteSpace: 'nowrap' }}>
          {slice.page + 1} / {slice.pageCount}
        </Text>
        <Button
          mode="bezeled"
          size="m"
          stretched
          disabled={loading || slice.page >= slice.pageCount - 1}
          onClick={() => setPage(slice.page + 1)}
        >
          Вперёд
        </Button>
      </div>
    </List>
  )
}
