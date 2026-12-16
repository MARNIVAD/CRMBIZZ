"""Shared FastAPI dependencies."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import (
    BusinessInactive,
    BusinessNotFound,
    InsufficientRole,
    InvalidTelegramAuth,
    UserInactive,
    UserNotRegistered,
)
from app.core.security import validate_init_data
from app.models.business import Business
from app.models.user import User, UserRole

__all__ = [
    "AdminUser",
    "BusinessOwnerUser",
    "CurrentBusiness",
    "CurrentUser",
    "DbSession",
    "OptionalTelegramId",
    "PartnerUser",
    "get_current_business",
    "get_current_user",
    "get_db",
    "get_optional_telegram_id",
    "require_admin",
    "require_business_owner",
    "require_partner",
]

DbSession = Annotated[AsyncSession, Depends(get_db)]


async def get_optional_telegram_id(
    x_telegram_init_data: Annotated[str | None, Header(description="Telegram WebApp initData")] = None,
    x_debug_telegram_id: Annotated[
        int | None, Header(description="DEV ONLY (AUTH_STUB_ENABLED): act as this Telegram user")
    ] = None,
) -> int | None:
    """Telegram user id of the caller, or ``None`` if the request is unauthenticated.

    Order: validated ``X-Telegram-Init-Data`` → (dev only) ``X-Debug-Telegram-Id``.
    """
    if x_telegram_init_data:
        return validate_init_data(
            x_telegram_init_data, settings.TELEGRAM_BOT_TOKEN, settings.TELEGRAM_INIT_DATA_MAX_AGE
        ).id
    if settings.AUTH_STUB_ENABLED and x_debug_telegram_id is not None:
        return x_debug_telegram_id
    return None


OptionalTelegramId = Annotated[int | None, Depends(get_optional_telegram_id)]


async def get_current_user(db: DbSession, telegram_id: OptionalTelegramId) -> User:
    """Resolve the ``users`` record of the authenticated Telegram account (STUB: no sessions/JWT yet).

    The platform admin (``TELEGRAM_ADMIN_ID``) is bootstrapped lazily: its ``users`` row with
    role ``admin`` is created and committed immediately on the first authenticated request
    (committed right away so a later error in the same request can't roll the row back).

    Raises:
        InvalidTelegramAuth: no credentials.
        UserNotRegistered: unknown account (business owners register via ``POST /businesses``).
        UserInactive: account is deactivated.
    """
    if telegram_id is None:
        raise InvalidTelegramAuth("Missing Telegram authentication")

    user = await db.scalar(select(User).where(User.telegram_id == telegram_id))
    if user is None and settings.TELEGRAM_ADMIN_ID > 0 and telegram_id == settings.TELEGRAM_ADMIN_ID:
        try:
            async with db.begin_nested():  # savepoint: a concurrent bootstrap must not poison the session
                db.add(User(telegram_id=telegram_id, role=UserRole.ADMIN))
        except IntegrityError:
            pass  # another request bootstrapped the admin first
        await db.commit()
        user = await db.scalar(select(User).where(User.telegram_id == telegram_id))
    if user is None:
        raise UserNotRegistered()
    if not user.is_active:
        raise UserInactive()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def _require_role(*roles: UserRole) -> Callable[[User], Coroutine[Any, Any, User]]:
    """Build a dependency that lets only users with one of ``roles`` through (403 otherwise)."""

    async def dependency(user: CurrentUser) -> User:
        if user.role not in roles:
            raise InsufficientRole(f"Required role: {' or '.join(role.value for role in roles)}")
        return user

    return dependency


require_business_owner = _require_role(UserRole.BUSINESS_OWNER)
require_partner = _require_role(UserRole.PARTNER)
require_admin = _require_role(UserRole.ADMIN)

BusinessOwnerUser = Annotated[User, Depends(require_business_owner)]
PartnerUser = Annotated[User, Depends(require_partner)]
AdminUser = Annotated[User, Depends(require_admin)]


async def get_current_business(db: DbSession, owner: BusinessOwnerUser) -> Business:
    """Tenant of the authenticated business owner.

    Raises:
        BusinessNotFound: the user has no business linked.
        BusinessInactive: business is deactivated.
    """
    if owner.business_id is None:
        raise BusinessNotFound()
    business = await db.get(Business, owner.business_id)
    if business is None:
        raise BusinessNotFound()
    if not business.is_active:
        raise BusinessInactive()
    return business


CurrentBusiness = Annotated[Business, Depends(get_current_business)]
