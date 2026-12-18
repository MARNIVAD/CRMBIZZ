#!/usr/bin/env sh
# Start the Telegram bot against the same database as the backend.
# Uses backend/.venv (install aiogram there: uv pip install --python backend/.venv/bin/python aiogram==3.*).
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/backend"
PYTHONPATH="$ROOT:$ROOT/backend" exec .venv/bin/python -m bot.main
