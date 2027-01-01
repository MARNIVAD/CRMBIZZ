import { Button } from '@telegram-apps/telegram-ui'

interface ErrorBannerProps {
  message: string
  onRetry: () => void
}

// Compact error strip with a retry button. Every screen that loads data from the API shows its failure this way.
export function ErrorBanner({ message, onRetry }: ErrorBannerProps) {
  return (
    <div role="alert" className="ui-banner">
      <span className="ui-banner-text">{message}</span>
      <Button size="s" mode="bezeled" onClick={onRetry}>
        Повторить
      </Button>
    </div>
  )
}
