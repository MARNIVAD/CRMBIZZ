import { useCallback, useEffect, useState } from 'react'
import { Button, Caption, List, Section } from '@telegram-apps/telegram-ui'
import { errorText, isAbort } from '../lib/api'
import { copyToClipboard } from '../lib/referral'
import {
  downloadBlob,
  fetchReferralLink,
  svgDataUri,
  svgToPngBlob,
  type ReferralLinkOverview,
} from '../lib/referralLinks'
import { ErrorBanner } from './ErrorBanner'
import { PageHeader } from './PageHeader'

const TOAST_MS = 1800

// Grey bars shown while the overview loads.
function Skeleton() {
  return (
    <div className="ui-card-stack" aria-label="Загрузка">
      {[0, 1, 2].map((i) => (
        <div key={i} className="ui-skeleton" />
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
      <PageHeader title="Привлечение клиентов" />

      {loading && <Skeleton />}

      {!loading && error !== null && <ErrorBanner message={error} onRetry={retry} />}

      {!loading && error === null && data !== null && (
        <>
          <Section header="Ваша ссылка">
            <div className="ui-card">
              {/* One line, cut with an ellipsis: the link never wraps onto a second line with a dangling symbol. */}
              <span className="ui-ellipsis" title={data.referral_link}>
                {data.referral_link}
              </span>
              <div className="ui-row">
                <Button size="s" onClick={() => void copy()}>
                  Копировать
                </Button>
                {toast !== null && <Caption>{toast}</Caption>}
              </div>
            </div>
          </Section>

          <Section header="QR-код">
            <div className="ui-card" style={{ justifyItems: 'center' }}>
              <img
                src={svgDataUri(data.qr_code_svg)}
                alt={`QR-код бизнеса ${data.business_name}`}
                width={220}
                height={220}
                style={{ background: '#ffffff', borderRadius: 12 }}
              />
              <Button size="s" onClick={() => void downloadPng()}>
                Скачать PNG
              </Button>
              {downloadError !== null && <Caption style={{ color: 'red' }}>{downloadError}</Caption>}
            </div>
          </Section>

          <Section header="Статистика">
            <div className="ui-card">
              <div className="ui-row">
                <span className="ui-card-label">Переходов</span>
                <span className="ui-row-value">{data.stats.total_clicks}</span>
              </div>
              <div className="ui-row">
                <span className="ui-card-label">Клиентов</span>
                <span className="ui-row-value">{data.stats.total_clients}</span>
              </div>
              <div className="ui-row">
                <span className="ui-card-label">Конверсия</span>
                <span className="ui-row-value">{data.stats.conversion_rate}%</span>
              </div>
            </div>
          </Section>
        </>
      )}
    </List>
  )
}
