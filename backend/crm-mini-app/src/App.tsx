import '@telegram-apps/telegram-ui/dist/styles.css'
import { AppRoot } from '@telegram-apps/telegram-ui'
import { CampaignDetails } from './components/CampaignDetails'
import { CampaignForm } from './components/CampaignForm'
import { CampaignsList } from './components/CampaignsList'
import { ClientsList } from './components/ClientsList'
import { MessageLogs } from './components/MessageLogs'
import { Referral } from './components/Referral'
import { StatsDashboard } from './components/StatsDashboard'
import { navigate, usePath } from './lib/router'

const CAMPAIGN_DETAILS = /^\/campaigns\/([0-9a-f-]{36})$/i
const linkStyle = { font: 'inherit', color: 'var(--tgui--link_color)', background: 'none', border: 0, padding: 0, cursor: 'pointer' } as const

function Screen({ path }: { path: string }) {
  if (path === '/campaigns') return <CampaignsList />
  if (path === '/campaigns/new') return <CampaignForm />
  if (path === '/journal') return <MessageLogs />
  if (path === '/referral') return <Referral />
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
      </nav>
      <StatsDashboard />
      <ClientsList />
    </>
  )
}

function App() {
  const path = usePath()
  return (
    <AppRoot>
      <Screen path={path} />
    </AppRoot>
  )
}

export default App
