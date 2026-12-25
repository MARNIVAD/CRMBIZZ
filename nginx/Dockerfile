# Static Mini App + reverse proxy to the FastAPI backend (same Docker network: backend_default).
# Build context is the repository root (see backend/docker-compose.yml), so the Mini App build is copied from there.
FROM nginx:alpine

COPY nginx/default.conf /etc/nginx/conf.d/default.conf
COPY nginx/proxy_headers.inc /etc/nginx/conf.d/proxy_headers.inc
# The Vite build output (run `npm run build` in backend/crm-mini-app before `docker compose build nginx`).
COPY backend/crm-mini-app/dist /usr/share/nginx/html
