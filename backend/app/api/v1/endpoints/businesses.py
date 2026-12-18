"""Business endpoints."""


from fastapi import APIRouter, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.v1.dependencies import CurrentBusiness, DbSession, OptionalTelegramId
from app.core.config import settings
from app.core.limits import limiter
from app.core.exceptions import BusinessAlreadyExists, InvalidTelegramAuth, RoleChangeNotAllowed
from app.models.business import Business
from app.models.user import User, UserRole
from app.schemas.business import BusinessCreate, BusinessResponse, BusinessUpdate
from app.services import referral_service

router = APIRouter(prefix="/businesses", tags=["businesses"])


@router.post("", response_model=BusinessResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(lambda: settings.RATE_LIMIT_AUTH)
async def create_business(
    request: Request, payload: BusinessCreate, db: DbSession, telegram_id: OptionalTelegramId
) -> Business:
    """Create the caller's business and generate its referral code.

    The owner is always the authenticated Telegram user (valid initData, or the dev header when the stub is on).
    Nothing in the body can choose the owner. Without any authentication the answer is 401.
    """
    if telegram_id is None:
        raise InvalidTelegramAuth("Authentication required")
    owner_id = telegram_id

    if settings.TELEGRAM_ADMIN_ID > 0 and owner_id == settings.TELEGRAM_ADMIN_ID:
        raise RoleChangeNotAllowed("The platform admin account cannot own a business")
    existing_user = await db.scalar(select(User).where(User.telegram_id == owner_id))
    if existing_user is not None and existing_user.role is not UserRole.BUSINESS_OWNER:
        raise RoleChangeNotAllowed("This Telegram account already has the role "
                                   f"'{existing_user.role.value}' and cannot own a business")
    if await db.scalar(select(Business.id).where(Business.owner_telegram_id == owner_id)):
        raise BusinessAlreadyExists()

    referrer = await referral_service.resolve_referrer(db, payload.referral_code)
    business = Business(
        owner_telegram_id=owner_id,
        name=payload.name,
        timezone=payload.timezone,
        referred_by_id=referrer.id if referrer else None,
        # referral_code stays NULL: the owner claims their own code once via PATCH /referrals/me.
    )
    db.add(business)
    try:
        await db.flush()  # business.id is generated application-side, flush surfaces unique violations
        if existing_user is None:
            db.add(User(telegram_id=owner_id, role=UserRole.BUSINESS_OWNER, business_id=business.id))
        else:  # pre-registered owner without a business yet
            existing_user.business_id = business.id
        await db.flush()
    except IntegrityError as exc:  # concurrent create for the same owner
        await db.rollback()
        raise BusinessAlreadyExists() from exc
    return business


@router.get("/me", response_model=BusinessResponse)
async def get_my_business(business: CurrentBusiness) -> Business:
    """Current business (resolved from Telegram auth)."""
    return business


@router.patch("/me", response_model=BusinessResponse)
async def update_my_business(payload: BusinessUpdate, business: CurrentBusiness, db: DbSession) -> Business:
    """Update name / timezone of the current business."""
    for field, value in payload.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(business, field, value)
    await db.flush()
    await db.refresh(business)
    return business
