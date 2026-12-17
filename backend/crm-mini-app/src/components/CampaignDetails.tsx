import { useEffect, useState } from 'react'
import { Button, Caption, Cell, List, Section, Title } from '@telegram-apps/telegram-ui'
import { apiRequest, errorText, isAbort, type Campaign } from '../lib/api'
import { formatCreatedAt, statusColor, statusLabel } from '../lib/campaigns'
import { navigate } from '../lib/router'

export function CampaignDetails({ id }: { id: string }) {
  const [campaign, setCampaign] = useState<Campaign | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    apiRequest<Campaign>(`/campaigns/${id}`, { signal: controller.signal })
      .then(setCampaign)
      .catch((e: unknown) => {
        if (!isAbort(e)) setError(errorText(e))
      })
    return () => controller.abort()
  }, [id])

  return (
    <List>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, padding: '24px 16px 8px' }}>
        <Title level="1" weight="1">
          {campaign?.name ?? 'Кампания'}
        </Title>
        <Button size="m" mode="bezeled" onClick={() => navigate('/campaigns')}>
          К списку
        </Button>
      </div>

      {error !== null && (
        <div style={{ padding: '8px 16px' }}>
          <Caption style={{ color: 'red' }}>{error}</Caption>
        </div>
      )}
      {error === null && campaign === null && (
        <div style={{ padding: '8px 16px' }}>
          <Caption>Загрузка…</Caption>
        </div>
      )}

      {campaign !== null && (
        <>
          <Section header="Итоги">
            <Cell after={<span style={{ color: statusColor(campaign.status), fontWeight: 600 }}>{statusLabel(campaign.status)}</span>}>Статус</Cell>
            <Cell after={campaign.sent_count}>Отправлено</Cell>
            <Cell after={formatCreatedAt(campaign.created_at)}>Создана</Cell>
          </Section>
          <Section header="Сегмент">
            <div style={{ padding: '12px 16px' }}>
              {Object.keys(campaign.segment_filter).length === 0
                ? 'Все клиенты'
                : Object.entries(campaign.segment_filter)
                    .map(([key, value]) => `${key}: ${value}`)
                    .join(', ')}
            </div>
          </Section>
          <Section header="Текст сообщения">
            <div style={{ padding: '12px 16px', whiteSpace: 'pre-wrap' }}>{campaign.message_text}</div>
          </Section>
        </>
      )}
    </List>
  )
}
