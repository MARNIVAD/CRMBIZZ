import type { ReactNode } from 'react'
import { Button, Title } from '@telegram-apps/telegram-ui'
import { navigate } from '../lib/router'

interface PageHeaderProps {
  title: string
  // Optional control on the right of the title (e.g. "Создать кампанию").
  action?: ReactNode
  // Tab roots (the bottom bar already switches between them) hide the link back to the home screen.
  backHome?: boolean
}

// The one header every inner screen uses: the \"← На главную\" link above the title.
export function PageHeader({ title, action, backHome = true }: PageHeaderProps) {
  return (
    <div className="ui-page-header">
      {backHome && (
        <div>
          <Button size="s" mode="plain" onClick={() => navigate('/')}>
            ← На главную
          </Button>
        </div>
      )}
      <div className="ui-page-title-row">
        <Title level="1" weight="1">
          {title}
        </Title>
        {action}
      </div>
    </div>
  )
}
