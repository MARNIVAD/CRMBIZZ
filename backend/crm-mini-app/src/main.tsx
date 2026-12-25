import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import * as Sentry from '@sentry/react'
import './index.css'
import App from './App.tsx'
import { initTelegram } from './telegram'

// Tell Telegram the app is ready (hides the loader) and apply its theme before the first screen renders.
initTelegram()

// Error monitoring. Without VITE_SENTRY_DSN the SDK does nothing (local development).
Sentry.init({
  dsn: import.meta.env.VITE_SENTRY_DSN || undefined,
  environment: import.meta.env.VITE_SENTRY_ENVIRONMENT || 'development',
  tracesSampleRate: 0.1,
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Sentry.ErrorBoundary fallback={<div>Что-то пошло не так. Перезагрузите страницу.</div>}>
      <App />
    </Sentry.ErrorBoundary>
  </StrictMode>,
)
