// Telegram Mini App bootstrap: signal readiness, expand to full height, and mirror the Telegram theme into CSS
// variables (--tg-theme-*). Runs once at start-up. Outside Telegram the SDK is absent and nothing happens.
import type { TelegramThemeParams } from './telegram.d'

// Maps Telegram's theme keys (bg_color, text_color, ...) onto the --tg-theme-* variables the stylesheet reads.
function applyTheme(params: TelegramThemeParams): void {
  const root = document.documentElement
  for (const key of Object.keys(params) as (keyof TelegramThemeParams)[]) {
    const value = params[key]
    if (typeof value === 'string') root.style.setProperty(`--tg-theme-${key.replace(/_/g, '-')}`, value)
  }
}

export function initTelegram(): void {
  const app = window.Telegram?.WebApp
  if (app === undefined) return

  // Tell Telegram the app is ready (hides its loader) and use the full height.
  app.ready()
  app.expand()
  applyTheme(app.themeParams)
  app.setHeaderColor?.('secondary_bg_color')
  app.setBackgroundColor?.(app.themeParams.bg_color ?? '#ffffff')
  // The user may switch Telegram's theme while the app is open: keep the variables in sync.
  app.onEvent?.('themeChanged', () => applyTheme(window.Telegram?.WebApp?.themeParams ?? {}))
}
