"""Trigger endpoints (CRUD only; execution lives in Celery tasks, currently stubs)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response, status
from sqlalchemy import select

from app.api.v1.dependencies import CurrentBusiness, DbSession
from app.core.exceptions import InvalidTriggerConfig, TriggerNotFound
from app.models.trigger import Trigger, TriggerType
from app.schemas.trigger import TriggerCreate, TriggerResponse, TriggerUpdate

router = APIRouter(prefix="/triggers", tags=["triggers"])


async def _get_trigger(db: DbSession, business_id: uuid.UUID, trigger_id: uuid.UUID) -> Trigger:
    trigger = await db.scalar(select(Trigger).where(Trigger.id == trigger_id, Trigger.business_id == business_id))
    if trigger is None:
        raise TriggerNotFound()
    return trigger


@router.get("", response_model=list[TriggerResponse])
async def list_triggers(business: CurrentBusiness, db: DbSession) -> list[Trigger]:
    """All triggers of the current business."""
    rows = await db.scalars(
        select(Trigger).where(Trigger.business_id == business.id).order_by(Trigger.created_at.desc(), Trigger.id)
    )
    return list(rows)


@router.post("", response_model=TriggerResponse, status_code=status.HTTP_201_CREATED)
async def create_trigger(payload: TriggerCreate, business: CurrentBusiness, db: DbSession) -> Trigger:
    """Create a trigger."""
    trigger = Trigger(business_id=business.id, **payload.model_dump())
    db.add(trigger)
    await db.flush()
    return trigger


@router.get("/{trigger_id}", response_model=TriggerResponse)
async def get_trigger(trigger_id: uuid.UUID, business: CurrentBusiness, db: DbSession) -> Trigger:
    """Get one trigger."""
    return await _get_trigger(db, business.id, trigger_id)


@router.patch("/{trigger_id}", response_model=TriggerResponse)
async def update_trigger(
    trigger_id: uuid.UUID, payload: TriggerUpdate, business: CurrentBusiness, db: DbSession
) -> Trigger:
    """Partially update a trigger."""
    trigger = await _get_trigger(db, business.id, trigger_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(trigger, field, value)
    if trigger.trigger_type is TriggerType.DAYS_SINCE_VISIT and not trigger.condition_value:
        raise InvalidTriggerConfig("condition_value (days) is required for days_since_visit")
    await db.flush()
    return trigger


@router.delete("/{trigger_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_trigger(trigger_id: uuid.UUID, business: CurrentBusiness, db: DbSession) -> Response:
    """Delete a trigger."""
    trigger = await _get_trigger(db, business.id, trigger_id)
    await db.delete(trigger)
    await db.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
