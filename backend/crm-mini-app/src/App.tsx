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
import { BottomTabBar } from './components/BottomTabBar'
import { Tariffs } from './components/Tariffs'
import { PartnerCodeAttach } from './components/PartnerCodeAttach'
import { probeIsAdmin } from './lib/admin'
import { fetchMyBusiness } from './lib/business'
import { parentPath, useTelegramBackButton } from './lib/backButton'
import { navigate, usePath } from './lib/router'

const CAMPAIGN_DETAILS = /^\/campaigns\/([0-9a-f-]{36})$/i
// Screens that show the bottom tab bar: the five main sections and the home screen.
const TAB_SCREENS = ['/', '/clients', '/campaigns', '/journal', '/partner', '/tariffs']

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
      <div className="ui-tiles" style={{ paddingTop: 16 }}>
        <button type="button" className="ui-tile" onClick={() => navigate('/register')}>
          Регистрация
        </button>
        {isAdmin && (
          <button type="button" className="ui-tile" onClick={() => navigate('/admin')}>
            Админка
          </button>
        )}
      </div>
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
  if (path === '/tariffs') return <Tariffs />
  const details = CAMPAIGN_DETAILS.exec(path)
  if (details !== null) return <CampaignDetails id={details[1]} />
  // The home screen: the metrics, then the sections that are not in the bottom tab bar as a two-column grid.
  // A grid of tiles replaces the old horizontal row of links, which could only be reached by scrolling sideways.
  return (
    <>
      <StatsDashboard />
      <PartnerCodeAttach />
      <div className="ui-tiles" style={{ paddingTop: 8 }}>
        <button type="button" className="ui-tile" onClick={() => navigate('/referral-links')}>
          Привлечение клиентов
        </button>
        <button type="button" className="ui-tile" onClick={() => navigate('/referral')}>
          Рефералка
        </button>
        {isAdmin && (
          <button type="button" className="ui-tile" onClick={() => navigate('/admin')}>
            Админка
          </button>
        )}
      </div>
      <ClientsList />
    </>
  )
}

function App() {
  const path = usePath()
  const isAdmin = useIsAdmin()
  const hasBusiness = useHasBusiness(path)
  useTelegramBackButton(parentPath(path))
  // The tab bar appears only once the user has a business: an unregistered user has nothing to navigate to.
  const showTabs = hasBusiness === true && TAB_SCREENS.includes(path)
  return (
    <AppRoot>
      <Screen path={path} isAdmin={isAdmin} hasBusiness={hasBusiness} />
      {showTabs && <BottomTabBar path={path} />}
      <TutorialModal />
    </AppRoot>
  )
}

export default App
