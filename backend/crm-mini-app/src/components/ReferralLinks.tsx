import { useCallback, useEffect, useState } from 'react'
import { Button, Caption, Card, List, Section, Text, Title } from '@telegram-apps/telegram-ui'
import { errorText, isAbort } from '../lib/api'
import { copyToClipboard } from '../lib/referral'
import {
  downloadBlob,
  fetchReferralLink,
  shortenLink,
  svgDataUri,
  svgToPngBlob,
  type ReferralLinkOverview,
} from '../lib/referralLinks'
import { navigate } from '../lib/router'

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

export function ReferralLinks() {
  const [data, setData] = useState<ReferralLinkOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)
  const [downloadError, setDownloadError] = useState<string | null>(null)

  const load = useCallback((signal?: AbortSignal) => {
    return fetchReferralLink(signal)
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

  const copy = async () => {
    if (data === null) return
    const ok = await copyToClipboard(data.referral_link)
    setToast(ok ? 'Скопировано' : 'Не удалось скопировать')
  }

  const downloadPng = async () => {
    if (data === null) return
    setDownloadError(null)
    try {
      const blob = await svgToPngBlob(data.qr_code_svg)
      downloadBlob(blob, `qr-${data.business_id}.png`)
    } catch {
      setDownloadError('Не удалось сохранить PNG')
    }
  }

  return (
    <List>
      <div style={{ padding: '24px 16px 8px' }}>
        <Button size="s" mode="plain" onClick={() => navigate('/')}>
          ← На главную
        </Button>
        <Title level="1" weight="1">
          Привлечение клиентов
        </Title>
      </div>

      {loading && <Skeleton />}

      {!loading && error !== null && (
        <Card style={cardStyle}>
          <Caption style={{ color: 'red' }}>{error}</Caption>{' '}
          <Button size="s" mode="plain" onClick={retry}>
            Повторить
          </Button>
        </Card>
      )}

      {!loading && error === null && data !== null && (
        <>
          <Section header="Ваша ссылка">
            <Card style={cardStyle}>
              <Text style={{ wordBreak: 'break-all' }}>{shortenLink(data.referral_link)}</Text>
              <div style={{ marginTop: 12, display: 'flex', alignItems: 'center', gap: 12 }}>
                <Button size="s" onClick={() => void copy()}>
                  Копировать
                </Button>
                {toast !== null && <Caption>{toast}</Caption>}
              </div>
            </Card>
          </Section>

          <Section header="QR-код">
            <Card style={{ ...cardStyle, display: 'grid', justifyItems: 'center', gap: 12 }}>
              <img
                src={svgDataUri(data.qr_code_svg)}
                alt={`QR-код бизнеса ${data.business_name}`}
                width={220}
                height={220}
                style={{ background: '#ffffff', borderRadius: 8 }}
              />
              <Button size="s" onClick={() => void downloadPng()}>
                Скачать PNG
              </Button>
              {downloadError !== null && <Caption style={{ color: 'red' }}>{downloadError}</Caption>}
            </Card>
          </Section>

          <Section header="Статистика">
            <Card style={cardStyle}>
              <Text>Переходов: {data.stats.total_clicks}</Text>
              <br />
              <Text>Клиентов: {data.stats.total_clients}</Text>
              <br />
              <Text>Конверсия: {data.stats.conversion_rate}%</Text>
            </Card>
          </Section>
        </>
      )}
    </List>
  )
}
