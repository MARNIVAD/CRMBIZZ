#!/usr/bin/env bash
# Deploy CRM_BIZZ on the VPS. Run it ON THE SERVER, from the project directory (see DEPLOY.md).
#
# Steps: 1) update the code  2) build the Mini App  3) publish it to nginx's root
#        4) rebuild and start the containers  5) apply database migrations
#
# Usage:  ./deploy.sh            deploy the current checkout
#         ./deploy.sh <commit>   check out a commit first (rollback: ./deploy.sh <old-commit>)
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE="docker compose -f $REPO_DIR/docker-compose.prod.yml --env-file $REPO_DIR/.env.prod"
WEB_ROOT="${WEB_ROOT:-/var/www/crm-mini-app}"

log() {
  printf '\n== %s ==\n' "$*"
}

cd "$REPO_DIR"

if [ ! -f .env.prod ]; then
  echo "ERROR: .env.prod is missing. Create it from .env.prod.example first (DEPLOY.md, step 3)." >&2
  exit 1
fi
if grep -q CHANGE_ME .env.prod; then
  echo "ERROR: .env.prod still contains CHANGE_ME placeholders. Fill them in first." >&2
  exit 1
fi

if [ "${SKIP_GIT:-0}" = "1" ]; then
  log "SKIP_GIT=1: code is already in place (rsync delivery), not touching git"
elif [ "$#" -ge 1 ]; then
  log "Checking out $1"
  git fetch --all --prune
  git checkout "$1"
else
  log "Updating code (git pull)"
  git pull --ff-only
fi

log "Building the Mini App"
cd "$REPO_DIR/backend/crm-mini-app"
npm ci
npm run build

log "Publishing the Mini App to $WEB_ROOT"
sudo mkdir -p "$WEB_ROOT"
# Replace the old build completely, so files from a previous build do not linger.
sudo find "$WEB_ROOT" -mindepth 1 -delete
sudo cp -r dist/. "$WEB_ROOT/"
sudo chown -R www-data:www-data "$WEB_ROOT"
rm -rf dist

cd "$REPO_DIR"
log "Building and starting the containers"
$COMPOSE up -d --build

log "Waiting for the backend to become healthy"
for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
    echo "backend is up"
    break
  fi
  sleep 2
done

log "Applying database migrations"
$COMPOSE exec -T backend alembic upgrade head

log "Health check"
curl -fsS http://127.0.0.1:8000/health
echo
echo "Deployed. Check the public site: curl -I https://crmbizz.ru"
