"""Campaign endpoints: CRUD and ``/send`` (delivery itself runs in the Celery task ``retention.send_campaign``)."""

import logging
import uuid

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select

from app.api.v1.dependencies import CurrentBusiness, DbSession
from app.core.config import settings
from app.core.exceptions import (
    CampaignNotFound,
    InvalidCampaignState,
    TaskQueueUnavailable,
)
from app.core.limits import limiter
from app.models.campaign import Campaign, CampaignStatus
from app.schemas.campaign import (
    CampaignCreate,
    CampaignResponse,
    CampaignSendResponse,
    CampaignUpdate,
)
from app.services import campaign_service
from app.services.subscription import ensure_active_subscription
from app.services.client_limit import client_limit_state, ensure_can_send_or_issue

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/campaigns", tags=["campaigns"])

_EDITABLE = (CampaignStatus.DRAFT, CampaignStatus.SCHEDULED)


async def _get_campaign(db: DbSession, business_id: uuid.UUID, campaign_id: uuid.UUID) -> Campaign:
    campaign = await db.scalar(
        select(Campaign).where(Campaign.id == campaign_id, Campaign.business_id == business_id)
    )
    if campaign is None:
        raise CampaignNotFound()
    return campaign


@router.get("", response_model=list[CampaignResponse])
async def list_campaigns(business: CurrentBusiness, db: DbSession) -> list[Campaign]:
    """All campaigns of the current business."""
    rows = await db.scalars(
        select(Campaign).where(Campaign.business_id == business.id).order_by(Campaign.created_at.desc(), Campaign.id)
    )
    return list(rows)


@router.post("", response_model=CampaignResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(lambda: settings.RATE_LIMIT_CAMPAIGN_CREATE)
async def create_campaign(
    request: Request, payload: CampaignCreate, business: CurrentBusiness, db: DbSession
) -> Campaign:
    """Create a campaign (``scheduled`` if ``scheduled_at`` is given, otherwise ``draft``)."""
    campaign = Campaign(
        business_id=business.id,
        status=CampaignStatus.SCHEDULED if payload.scheduled_at else CampaignStatus.DRAFT,
        **payload.model_dump(),
    )
    db.add(campaign)
    await db.flush()
    return campaign


@router.get("/{campaign_id}", response_model=CampaignResponse)
async def get_campaign(campaign_id: uuid.UUID, business: CurrentBusiness, db: DbSession) -> Campaign:
    """Get one campaign."""
    return await _get_campaign(db, business.id, campaign_id)


@router.patch("/{campaign_id}", response_model=CampaignResponse)
async def update_campaign(
    campaign_id: uuid.UUID, payload: CampaignUpdate, business: CurrentBusiness, db: DbSession
) -> Campaign:
    """Update a draft/scheduled campaign."""
    campaign = await _get_campaign(db, business.id, campaign_id)
    if campaign.status not in _EDITABLE:
        raise InvalidCampaignState()
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(campaign, field, value)
    if "scheduled_at" in payload.model_fields_set:
        campaign.status = CampaignStatus.SCHEDULED if campaign.scheduled_at else CampaignStatus.DRAFT
    await db.flush()
    return campaign


@router.post(
    "/{campaign_id}/send",
    response_model=CampaignSendResponse,
    responses={
        status.HTTP_404_NOT_FOUND: {"description": "Campaign not found in your business"},
        status.HTTP_409_CONFLICT: {"description": "Campaign is not draft/scheduled (already sent or sending)"},
        status.HTTP_422_UNPROCESSABLE_ENTITY: {"description": "segment_filter has unsupported keys/values"},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "Task queue unavailable; the campaign was NOT started"},
    },
)
async def send_campaign(campaign_id: uuid.UUID, business: CurrentBusiness, db: DbSession) -> CampaignSendResponse:
    """Start sending: draft/scheduled -> ``sending`` and enqueue the Celery task.

    The status change is committed BEFORE the task is enqueued (the worker must see ``sending``);
    if the queue is down the status is rolled back to what it was, so the owner can simply retry.
    """
    ensure_active_subscription(business)  # before the status changes: an expired owner must not start a send
    # A mass mailing needs room in the active base: at 100% of the limit it is refused, the owner goes to tariffs.
    state = await client_limit_state(db, business.id)
    ensure_can_send_or_issue(state)
    campaign, previous_status = await campaign_service.start_campaign(db, business.id, campaign_id)
    await db.commit()

    try:
        from app.tasks.retention_tasks import send_campaign as send_campaign_task

        send_campaign_task.delay(str(campaign.id))
    except Exception:
        logger.exception("Could not enqueue send_campaign for campaign %s", campaign.id)
        campaign.status = previous_status
        await db.commit()
        raise TaskQueueUnavailable() from None

    return CampaignSendResponse(status="sending", campaign_id=campaign.id)


@router.delete("/{campaign_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_campaign(campaign_id: uuid.UUID, business: CurrentBusiness, db: DbSession) -> Response:
    """Delete a campaign that isn't currently sending."""
    campaign = await _get_campaign(db, business.id, campaign_id)
    if campaign.status is CampaignStatus.SENDING:
        raise InvalidCampaignState("Campaign is being sent right now")
    await db.delete(campaign)
    await db.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
