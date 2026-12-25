# Static Mini App + reverse proxy to the FastAPI backend (same Docker network: backend_default).
# Build context is the repository root (see backend/docker-compose.yml), so the Mini App build is copied from there.
#
# First certificate (run once, after the DNS records point to this server and port 80 is reachable):
#   docker compose -f backend/docker-compose.yml run --rm --entrypoint "" certbot certbot certonly \
#     --webroot -w /var/www/certbot -d crmbizz.ru -d www.crmbizz.ru \
#     --email <your-email> --agree-tos --no-eff-email
# Then switch nginx to HTTPS (default.conf becomes the https.conf content):
#   cp nginx/https.conf nginx/default.conf
#   docker compose -f backend/docker-compose.yml up -d --build nginx
FROM nginx:alpine

COPY nginx/default.conf /etc/nginx/conf.d/default.conf
COPY nginx/proxy_headers.inc /etc/nginx/conf.d/proxy_headers.inc
# The Vite build output (run `npm run build` in backend/crm-mini-app before `docker compose build nginx`).
COPY backend/crm-mini-app/dist /usr/share/nginx/html
