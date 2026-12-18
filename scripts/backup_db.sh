#!/usr/bin/env bash
# Back up the CRM database to a compressed custom-format dump.
#
# Usage:  scripts/backup_db.sh
# Output: $BACKUP_DIR/crm_backup_YYYY-MM-DD_HH-MM.dump (default BACKUP_DIR: <repo>/backups)
# Rotation: dumps older than $BACKUP_RETENTION_DAYS (default 7) are deleted after a successful backup.
#
# pg_dump runs INSIDE the db container, so its version always matches the server (a dump made by a newer
# client cannot be read by an older server). Connection settings come from backend/.env.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
# Dev stack by default. Production (cron on the VPS): COMPOSE_FILE=docker-compose.prod.yml ENV_FILE=.env.prod
COMPOSE_FILE="${COMPOSE_FILE:-$REPO_DIR/backend/docker-compose.yml}"
ENV_FILE="${ENV_FILE:-$REPO_DIR/backend/.env}"
BACKUP_DIR="${BACKUP_DIR:-$REPO_DIR/backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-7}"

log() {
  printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"
}

# Read one KEY=value without executing the file (passwords may contain shell characters).
env_value() {
  local key="$1"
  [ -f "$ENV_FILE" ] || return 1
  grep -m1 "^${key}=" "$ENV_FILE" | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//'
}

DB_USER="${POSTGRES_USER:-$(env_value POSTGRES_USER || true)}"
DB_PASSWORD="${POSTGRES_PASSWORD:-$(env_value POSTGRES_PASSWORD || true)}"
DB_NAME="${POSTGRES_DB:-$(env_value POSTGRES_DB || true)}"

if [ -z "$DB_USER" ] || [ -z "$DB_NAME" ] || [ -z "$DB_PASSWORD" ]; then
  log "ERROR: POSTGRES_USER, POSTGRES_PASSWORD and POSTGRES_DB must be set in $ENV_FILE"
  exit 1
fi

mkdir -p "$BACKUP_DIR"
STAMP="$(date '+%Y-%m-%d_%H-%M')"
OUT="$BACKUP_DIR/crm_backup_${STAMP}.dump"
TMP="${OUT}.partial"

log "Backup started: database=$DB_NAME (container db, localhost:5433) -> $OUT"

# The dump is written to stdout of the container and redirected to the host file. The password goes into the
# container environment for this one command, not onto the host command line.
if ! docker compose -f "$COMPOSE_FILE" exec -T -e PGPASSWORD="$DB_PASSWORD" db \
    pg_dump --format=custom --compress=9 --no-owner --no-privileges -U "$DB_USER" "$DB_NAME" > "$TMP"; then
  rm -f "$TMP"
  log "ERROR: pg_dump failed; no backup written"
  exit 1
fi

# Only a complete dump gets the final name: a failed run never leaves a file that looks like a backup.
mv "$TMP" "$OUT"
SIZE="$(du -h "$OUT" | cut -f1)"
log "Backup finished: $OUT ($SIZE)"

DELETED="$(find "$BACKUP_DIR" -maxdepth 1 -name 'crm_backup_*.dump' -mtime +"$RETENTION_DAYS" -print -delete | wc -l)"
log "Rotation: removed $DELETED backup(s) older than $RETENTION_DAYS day(s)"
