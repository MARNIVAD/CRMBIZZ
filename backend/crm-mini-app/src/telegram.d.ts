// Typing of the Telegram Mini App SDK (telegram-web-app.js, loaded in index.html).
// Only the parts the app reads; the SDK is absent outside Telegram (e.g. the local browser).
export interface TelegramThemeParams {
  bg_color?: string
  text_color?: string
  hint_color?: string
  link_color?: string
  button_color?: string
  button_text_color?: string
  secondary_bg_color?: string
  destructive_text_color?: string
}

export interface TelegramWebApp {
  initData: string
  themeParams: TelegramThemeParams
  colorScheme?: 'light' | 'dark'
  ready: () => void
  expand: () => void
  setHeaderColor?: (color: string) => void
  setBackgroundColor?: (color: string) => void
  onEvent?: (event: string, handler: () => void) => void
  // Telegram's own back arrow in the header: shown only while a screen has a parent.
  BackButton?: {
    isVisible: boolean
    show: () => void
    hide: () => void
    onClick: (handler: () => void) => void
    offClick: (handler: () => void) => void
  }
}

declare global {
  interface Window {
    Telegram?: {
      WebApp?: TelegramWebApp
    }
  }
}
