"""Test configuration.

Tests that need PostgreSQL run against the TEST database only, never the development one (``crm_bizz``).

The test database URL is ``TEST_DATABASE_URL`` if set. Otherwise it is built from ``backend/.env``
(POSTGRES_USER / POSTGRES_PASSWORD) with the host the compose file publishes: ``localhost:5433``, database
``crm_test``. The URL is exported as ``DATABASE_URL`` before the application is imported, because the engine
is created at import time. Inside the compose network the host would be ``db``, which is not resolvable from the host.
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote

TEST_DB_NAME = "crm_test"
LOCAL_DB_PORT = "5433"  # docker-compose.yml publishes the db service as 127.0.0.1:5433 -> 5432


def _env_file_value(key: str) -> str | None:
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.is_file():
        return None
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1].strip()
    return None


def _default_test_url() -> str | None:
    user = os.environ.get("POSTGRES_USER") or _env_file_value("POSTGRES_USER")
    password = os.environ.get("POSTGRES_PASSWORD") or _env_file_value("POSTGRES_PASSWORD")
    if not user or password is None:
        return None
    return f"postgresql+asyncpg://{quote(user)}:{quote(password)}@localhost:{LOCAL_DB_PORT}/{TEST_DB_NAME}"


_TEST_DB = os.environ.get("TEST_DATABASE_URL") or _default_test_url()
if _TEST_DB:
    os.environ["TEST_DATABASE_URL"] = _TEST_DB
    os.environ["DATABASE_URL"] = _TEST_DB
    os.environ["ENVIRONMENT"] = "development"
    os.environ["AUTH_STUB_ENABLED"] = "true"
    os.environ["TELEGRAM_ADMIN_ID"] = "999"
    # Tests make many requests from one client: keep the rate limiter out of the way (it has its own tests).
    os.environ["RATE_LIMIT_ENABLED"] = "false"


import httpx  # noqa: E402  (after the environment is set above, the app reads it at import time)
import pytest  # noqa: E402
from collections.abc import AsyncIterator  # noqa: E402


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    """Shared API client for tests that do not define their own. Modules with a local ``http`` keep theirs."""
    from app.core.database import engine
    from app.main import app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await engine.dispose()  # pooled connections belong to this test's event loop
