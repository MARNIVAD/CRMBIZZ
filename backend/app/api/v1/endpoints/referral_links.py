"""Referral link and QR code of a business, plus the public click tracking endpoint."""


from fastapi import APIRouter, Request, status

from app.api.v1.dependencies import CurrentBusiness, DbSession
from app.core.config import settings
from app.core.exceptions import BusinessNotFound
from app.core.limits import limiter
from app.schemas.referral_links import ClickIn, ClickOut, LinkStatsOut, ReferralLinkOut
from app.services import referral_links

router = APIRouter(tags=["referral-links"])


@router.get("/referral-links/me", response_model=ReferralLinkOut)
async def my_referral_link(business: CurrentBusiness, db: DbSession) -> ReferralLinkOut:
    """The owner's business: its Telegram link, QR code (SVG) and click/client statistics."""
    link = referral_links.referral_link(business.id)
    stats = await referral_links.link_stats(db, business.id)
    return ReferralLinkOut(
        business_id=business.id,
        business_name=business.name,
        referral_link=link,
        qr_code_svg=referral_links.qr_svg(link),
        stats=LinkStatsOut(
            total_clicks=stats.total_clicks,
            total_clients=stats.total_clients,
            conversion_rate=stats.conversion_rate,
        ),
    )


@router.post(
    "/track/click",
    response_model=ClickOut,
    status_code=status.HTTP_201_CREATED,
    responses={status.HTTP_404_NOT_FOUND: {"description": "Business not found or inactive"}},
)
@limiter.limit(lambda: settings.RATE_LIMIT_PUBLIC)
async def track_click(request: Request, payload: ClickIn, db: DbSession) -> ClickOut:
    """Count a visit to a business' link or QR code. Public: the caller is an anonymous customer."""
    if not await referral_links.record_click(db, payload.business_id, payload.source):
        raise BusinessNotFound()
    return ClickOut(success=True)

