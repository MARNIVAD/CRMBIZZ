// Typing of the Telegram Mini App SDK (telegram-web-app.js, loaded in index.html).
// Only the parts the app reads; the SDK is absent outside Telegram (e.g. the local browser).
interface TelegramWebApp {
  initData: string
}

interface Window {
  Telegram?: {
    WebApp?: TelegramWebApp
  }
}
