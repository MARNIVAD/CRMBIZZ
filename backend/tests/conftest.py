"""Test configuration.

Tests that need PostgreSQL (row locks, partial unique indexes) run only when ``TEST_DATABASE_URL`` is set,
and then against THAT database, never the development one. The URL is exported as ``DATABASE_URL`` before
the application is imported, because the engine is created at import time.
"""

from __future__ import annotations

import os

_TEST_DB = os.environ.get("TEST_DATABASE_URL")
if _TEST_DB:
    os.environ["DATABASE_URL"] = _TEST_DB
    os.environ["ENVIRONMENT"] = "development"
    os.environ["AUTH_STUB_ENABLED"] = "true"
    os.environ["TELEGRAM_ADMIN_ID"] = "999"
