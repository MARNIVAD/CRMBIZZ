#!/usr/bin/env bash
# Restore a backup made by scripts/backup_db.sh into the database named in backend/.env.
#
# Usage:  scripts/restore_db.sh path/to/crm_backup_YYYY-MM-DD_HH-MM.dump
#
# DESTRUCTIVE: the tables of the target database are dropped and replaced by the backup.
# The script shows the target and asks for confirmation: nothing is restored unless you type the database name.
# pg_restore runs INSIDE the db container, so its version matches the server.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
COMPOSE_FILE="$REPO_DIR/backend/docker-compose.yml"
ENV_FILE="$REPO_DIR/backend/.env"
CONTAINER_DUMP="/tmp/restore_input.dump"

log() {
  printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"
}

env_value() {
  local key="$1"
  [ -f "$ENV_FILE" ] || return 1
  grep -m1 "^${key}=" "$ENV_FILE" | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//'
}

if [ $# -ne 1 ]; then
  echo "Usage: $0 path/to/backup.dump" >&2
  exit 2
fi

BACKUP_FILE="$1"
if [ ! -f "$BACKUP_FILE" ]; then
  log "ERROR: backup file not found: $BACKUP_FILE"
  exit 1
fi

DB_USER="${POSTGRES_USER:-$(env_value POSTGRES_USER || true)}"
DB_PASSWORD="${POSTGRES_PASSWORD:-$(env_value POSTGRES_PASSWORD || true)}"
DB_NAME="${POSTGRES_DB:-$(env_value POSTGRES_DB || true)}"
if [ -z "$DB_USER" ] || [ -z "$DB_NAME" ] || [ -z "$DB_PASSWORD" ]; then
  log "ERROR: POSTGRES_USER, POSTGRES_PASSWORD and POSTGRES_DB must be set in $ENV_FILE"
  exit 1
fi

log "Backup:   $BACKUP_FILE"
log "Target:   database '$DB_NAME' in the db container (localhost:5433), user $DB_USER"
log "WARNING:  the tables of '$DB_NAME' will be dropped and replaced by the backup."
printf 'Type the database name (%s) to confirm, anything else cancels: ' "$DB_NAME"
read -r CONFIRM
if [ "$CONFIRM" != "$DB_NAME" ]; then
  log "Cancelled. Nothing was changed."
  exit 1
fi

# Check 1: the file must exist and be non-empty (a 0-byte dump is never a backup).
if [ ! -s "$BACKUP_FILE" ]; then
  log "ERROR: $BACKUP_FILE is empty or missing; refusing to restore"
  exit 1
fi

# Check 2: the file must be a custom-format dump. pg_restore --list reads only the table of contents and
# changes nothing. It runs on the HOST with the file as an argument (not on stdin, not in the container):
# on the host it reads the dump fine, and a wrong file fails here, before the database is touched.
if ! pg_restore --list "$BACKUP_FILE" >/dev/null 2>&1; then
  log "ERROR: $BACKUP_FILE is not a custom-format pg_dump file"
  exit 1
fi

# Copy the dump into the db container. docker compose cp must succeed and the file must be there.
if ! docker compose -f "$COMPOSE_FILE" cp "$BACKUP_FILE" "db:$CONTAINER_DUMP" >/dev/null; then
  log "ERROR: could not copy the dump into the db container"
  exit 1
fi
if ! docker compose -f "$COMPOSE_FILE" exec -T db test -s "$CONTAINER_DUMP"; then
  log "ERROR: the dump is missing or empty inside the db container"
  docker compose -f "$COMPOSE_FILE" exec -T db rm -f "$CONTAINER_DUMP" >/dev/null 2>&1 || true
  exit 1
fi

log "Restoring..."
if docker compose -f "$COMPOSE_FILE" exec -T -e PGPASSWORD="$DB_PASSWORD" db \
    pg_restore --clean --if-exists --no-owner --no-privileges -U "$DB_USER" -d "$DB_NAME" "$CONTAINER_DUMP"; then
  docker compose -f "$COMPOSE_FILE" exec -T db rm -f "$CONTAINER_DUMP"
  log "Restore finished."
else
  status=$?
  docker compose -f "$COMPOSE_FILE" exec -T db rm -f "$CONTAINER_DUMP" || true
  log "ERROR: pg_restore exited with code $status (check the messages above)"
  exit "$status"
fi
