import { useEffect } from 'react'
import { navigate } from './router'

// The screen one level up for a path, or null on the home screen (where there is nothing to go back to).
export function parentPath(path: string): string | null {
  if (path === '/') return null
  if (/^\/campaigns\/[^/]+$/.test(path) || path === '/campaigns/new') return '/campaigns'
  if (path === '/clients/new') return '/clients'
  return '/'
}

// Telegram's own back arrow in the header. It moves to the parent screen, so the Mini App is never closed by it.
// Outside Telegram the SDK is absent and this does nothing.
export function useTelegramBackButton(parent: string | null): void {
  useEffect(() => {
    const back = window.Telegram?.WebApp?.BackButton
    if (back === undefined) return
    if (parent === null) {
      back.hide()
      return
    }
    const onClick = () => navigate(parent)
    back.show()
    back.onClick(onClick)
    return () => {
      back.offClick(onClick)
      back.hide()
    }
  }, [parent])
}
