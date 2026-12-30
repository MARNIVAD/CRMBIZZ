import { navigate } from '../lib/router'

const TABS = [
  { path: '/', label: 'Главная', icon: '🏠' },
  { path: '/clients', label: 'Клиенты', icon: '👥' },
  { path: '/campaigns', label: 'Кампании', icon: '📣' },
  { path: '/journal', label: 'Журнал', icon: '🧾' },
  { path: '/tariffs', label: 'Тарифы', icon: '💳' },
  { path: '/partner', label: 'Партнёрам', icon: '🤝' },
] as const

// The tab is active on its own screen and on the screens nested under it (e.g. /campaigns/new).
function isActive(tabPath: string, path: string): boolean {
  if (tabPath === '/') return path === '/'
  return path === tabPath || path.startsWith(`${tabPath}/`)
}

// Fixed bottom navigation for the main sections. Its height and the home-indicator inset are handled in CSS.
export function BottomTabBar({ path }: { path: string }) {
  return (
    <nav className="ui-tabbar" aria-label="Основные разделы">
      {TABS.map((tab) => {
        const active = isActive(tab.path, path)
        return (
          <button
            key={tab.path}
            type="button"
            className="ui-tab"
            aria-current={active ? 'page' : undefined}
            onClick={() => navigate(tab.path)}
          >
            <span className="ui-tab-icon" aria-hidden="true">
              {tab.icon}
            </span>
            <span className="ui-tab-label">{tab.label}</span>
          </button>
        )
      })}
    </nav>
  )
}
