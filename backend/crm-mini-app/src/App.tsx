import '@telegram-apps/telegram-ui/dist/styles.css'
import { AppRoot } from '@telegram-apps/telegram-ui'
import { ClientsList } from './components/ClientsList'
import { StatsDashboard } from './components/StatsDashboard'

function App() {
  return (
    <AppRoot>
      <StatsDashboard />
      <ClientsList />
    </AppRoot>
  )
}

export default App
