"""Aggregates all v1 routers."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import (
    admin,
    auth,
    businesses,
    campaigns,
    clients,
    message_logs,
    payments,
    promos,
    qr,
    returns,
    stats,
    triggers,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(qr.router)
api_router.include_router(businesses.router)
api_router.include_router(clients.router)
api_router.include_router(returns.router)
api_router.include_router(triggers.router)
api_router.include_router(campaigns.router)
api_router.include_router(promos.router)
api_router.include_router(message_logs.router)
api_router.include_router(stats.router)
api_router.include_router(payments.router)
api_router.include_router(payments.webhooks_router)
api_router.include_router(admin.router)
