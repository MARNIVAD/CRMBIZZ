import { useEffect, useState } from 'react'
import '@telegram-apps/telegram-ui/dist/styles.css'
import { AppRoot } from '@telegram-apps/telegram-ui'
import { AdminPanel } from './components/AdminPanel'
import { CampaignDetails } from './components/CampaignDetails'
import { CampaignForm } from './components/CampaignForm'
import { CampaignsList } from './components/CampaignsList'
import { ClientForm } from './components/ClientForm'
import { ClientsList } from './components/ClientsList'
import { MessageLogs } from './components/MessageLogs'
import { ReferralLinks } from './components/ReferralLinks'
import { RegisterBusiness } from './components/RegisterBusiness'
import { Partner } from './components/Partner'
import { Referral } from './components/Referral'
import { StatsDashboard } from './components/StatsDashboard'
import { TutorialModal } from './components/TutorialModal'
import { probeIsAdmin } from './lib/admin'
import { fetchMyBusiness } from './lib/business'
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

// Whether the caller has a business yet: null while the check runs, then true/false (404 = no business).
// It is checked again on every route change, so the home screen sees a business created on /register.
function useHasBusiness(path: string): boolean | null {
  const [hasBusiness, setHasBusiness] = useState<boolean | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    fetchMyBusiness(controller.signal)
      .then((business) => setHasBusiness(business !== null))
      .catch(() => {
        if (!controller.signal.aborted) setHasBusiness(false)
      })
    return () => controller.abort()
  }, [path])
  return hasBusiness
}

function Screen({ path, isAdmin, hasBusiness }: { path: string; isAdmin: boolean; hasBusiness: boolean | null }) {
  // Screens that do not need a business: registration itself and the platform admin panel.
  if (path === '/register') return <RegisterBusiness />
  if (path === '/admin') return <AdminPanel />
  // Until the business check answers, the home screen stays empty (no flicker of links the user cannot use).
  if (hasBusiness === null) return null
  if (!hasBusiness) {
    return (
      <nav style={{ display: 'flex', gap: 16, padding: '16px' }}>
        <button type="button" onClick={() => navigate('/register')} style={linkStyle}>
          Регистрация →
        </button>
        {isAdmin && (
          <button type="button" onClick={() => navigate('/admin')} style={linkStyle}>
            Админка →
          </button>
        )}
      </nav>
    )
  }
  if (path === '/campaigns') return <CampaignsList />
  if (path === '/campaigns/new') return <CampaignForm />
  if (path === '/clients') return <ClientsList />
  if (path === '/clients/new') return <ClientForm />
  if (path === '/journal') return <MessageLogs />
  if (path === '/referral') return <Referral />
  if (path === '/partner') return <Partner />
  if (path === '/referral-links') return <ReferralLinks />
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
        <button type="button" onClick={() => navigate('/partner')} style={linkStyle}>
          Партнерам →
        </button>
        <button type="button" onClick={() => navigate('/referral-links')} style={linkStyle}>
          Привлечение →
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
  const hasBusiness = useHasBusiness(path)
  return (
    <AppRoot>
      <Screen path={path} isAdmin={isAdmin} hasBusiness={hasBusiness} />
      <TutorialModal />
    </AppRoot>
  )
}

export default App
