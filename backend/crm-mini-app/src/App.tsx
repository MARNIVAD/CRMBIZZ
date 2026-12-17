import { useEffect, useState } from 'react'
import '@telegram-apps/telegram-ui/dist/styles.css'
import { AppRoot } from '@telegram-apps/telegram-ui'
import { AdminPanel } from './components/AdminPanel'
import { CampaignDetails } from './components/CampaignDetails'
import { CampaignForm } from './components/CampaignForm'
import { CampaignsList } from './components/CampaignsList'
import { ClientsList } from './components/ClientsList'
import { MessageLogs } from './components/MessageLogs'
import { Referral } from './components/Referral'
import { StatsDashboard } from './components/StatsDashboard'
import { probeIsAdmin } from './lib/admin'
import { navigate, usePath } from './lib/router'

const CAMPAIGN_DETAILS = /^\/campaigns\/([0-9a-f-]{36})$/i
const linkStyle = { font: 'inherit', color: 'var(--tgui--link_color)', background: 'none', border: 0, padding: 0, cursor: 'pointer' } as const

// Shown only to the platform admin: the probe is a real admin request (200 = admin, 403 = not).
function useIsAdmin(): boolean {
  const [isAdmin, setIsAdmin] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    void probeIsAdmin(controller.signal).then(setIsAdmin)
    return () => controller.abort()
  }, [])
  return isAdmin
}

function Screen({ path, isAdmin }: { path: string; isAdmin: boolean }) {
  if (path === '/campaigns') return <CampaignsList />
  if (path === '/campaigns/new') return <CampaignForm />
  if (path === '/journal') return <MessageLogs />
  if (path === '/referral') return <Referral />
  if (path === '/admin') return <AdminPanel />
  const details = CAMPAIGN_DETAILS.exec(path)
  if (details !== null) return <CampaignDetails id={details[1]} />
  return (
    <>
      <nav style={{ display: 'flex', gap: 16, padding: '16px 16px 0' }}>
        <button type="button" onClick={() => navigate('/campaigns')} style={linkStyle}>
          Кампании →
        </button>
        <button type="button" onClick={() => navigate('/journal')} style={linkStyle}>
          Журнал →
        </button>
        <button type="button" onClick={() => navigate('/referral')} style={linkStyle}>
          Рефералка →
        </button>
        {isAdmin && (
          <button type="button" onClick={() => navigate('/admin')} style={linkStyle}>
            Админка →
          </button>
        )}
      </nav>
      <StatsDashboard />
      <ClientsList />
    </>
  )
}

function App() {
  const path = usePath()
  const isAdmin = useIsAdmin()
  return (
    <AppRoot>
      <Screen path={path} isAdmin={isAdmin} />
    </AppRoot>
  )
}

export default App
