// Base URL of the CRM API. Set at build time with VITE_API_BASE.
// Production (default): "/api/v1" -- same origin as the Mini App, nginx proxies it to the backend.
// Development: set VITE_API_BASE=http://localhost:8000/api/v1 in a local .env.development file (see README).
export const API_BASE: string = import.meta.env.VITE_API_BASE ?? '/api/v1'
