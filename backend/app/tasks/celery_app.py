"""Celery application."""

from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery(
    "crm_bizz",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.tasks.retention_tasks", "app.tasks.billing_tasks", "app.tasks.broadcast_tasks", "app.tasks.subscription_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    result_expires=3600,
    beat_schedule={
        "check-triggers-hourly": {"task": "retention.check_triggers", "schedule": 3600.0},
        "check-expiring-subscriptions-daily": {
            "task": "subscription.check_expiring_subscriptions",
            "schedule": crontab(hour=10, minute=0),
        },
    },
)
