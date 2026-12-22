"""FastAPI application entrypoint."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import sentry_sdk
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import text
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.v1.router import api_router
from app.billing.qr_generator import qr_directory
from app.core.config import settings
from app.core.database import engine
from app.core.exceptions import AppException
from app.core.limits import limiter, retry_after_message

# Sentry is initialised before the app is built so that every request and DB query is instrumented.
# The DSN comes from settings (.env is read by pydantic-settings, not into os.environ). Without a DSN the SDK is a no-op.
sentry_sdk.init(
    dsn=settings.SENTRY_DSN or None,
    environment=settings.ENVIRONMENT,
    integrations=[FastApiIntegration(), SqlalchemyIntegration()],
    traces_sample_rate=settings.SENTRY_TRACES_SAMPLE_RATE,
)

logging.basicConfig(level=settings.LOG_LEVEL.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Prepare static dirs on startup, dispose the DB pool on shutdown."""
    qr_directory()
    yield
    await engine.dispose()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

# CORS whitelist: only the configured origins (ALLOWED_ORIGINS / CORS_ORIGINS). Credentials are never sent
# with a wildcard, because browsers refuse that combination.
_wildcard_origins = "*" in settings.CORS_ORIGINS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=not _wildcard_origins,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Telegram-Init-Data", "X-Debug-Telegram-Id"],
)

# Security headers on every response.
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Content-Security-Policy": "default-src 'self'; script-src 'self' https://telegram.org; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response


# Request size: 50 MB for the two upload endpoints, 10 MB for everything else (checked on Content-Length).
_UPLOAD_PATHS = ("/payments/upload_screenshot", "/clients/upload-sales-csv")


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        length = request.headers.get("content-length")
        if length is not None and length.isdigit():
            is_upload = request.url.path.endswith(_UPLOAD_PATHS)
            limit = settings.MAX_UPLOAD_BYTES if is_upload else settings.MAX_BODY_BYTES
            if int(length) > limit:
                return JSONResponse(
                    status_code=413,
                    content={"success": False, "code": "payload_too_large", "detail": "Слишком большой запрос"},
                )
        return await call_next(request)


async def _rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    """429 with Retry-After (seconds until the window resets) and a Russian message, in the API error format."""
    # limits.RateLimitItem keeps its window in GRANULARITY (an enum member with .seconds); the lowercase
    # attribute does not exist, so reading it always fell back to 60 and "5 per hour" was answered Retry-After: 60.
    granularity = getattr(exc.limit.limit, "GRANULARITY", None)
    window = int(granularity.seconds) if granularity is not None else 60
    return JSONResponse(
        status_code=429,
        headers={"Retry-After": str(window)},
        content={"success": False, "code": "rate_limited", "detail": retry_after_message(window)},
    )


app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(BodySizeLimitMiddleware)


@app.exception_handler(AppException)
async def app_exception_handler(_: Request, exc: AppException) -> JSONResponse:
    """Translate domain exceptions into a uniform JSON error."""
    return JSONResponse(
        status_code=exc.status_code, content={"success": False, "code": exc.code, "detail": exc.detail}
    )


settings.STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=settings.STATIC_DIR), name="static")
app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/health", tags=["health"])
async def health() -> JSONResponse:
    """Liveness + DB connectivity check (503 if the database is unreachable)."""
    checks: dict[str, Any] = {"status": "ok", "database": "ok"}
    status_code = 200
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        logger.exception("Health check: database unreachable")
        checks.update(status="degraded", database="unavailable")
        status_code = 503
    return JSONResponse(status_code=status_code, content=checks)
