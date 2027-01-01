"""Business-scoped 4-digit codes: kassa redemption and partner attachment.

Kassa (``KASSA-XXXX``): the code belongs to one business. Redeeming it is scoped to the caller's business, the row is
locked (``FOR UPDATE``) and a second redemption is refused with 409. A code of another business looks exactly like an
unknown one (404), so nothing leaks.

Partner (``PART-XXXX``): a business that types a partner code is attached to that partner and gets the client discount,
once. The discount logic itself (10%, 3 months, commission) lives in ``partner_promo`` and ``referral_commission``;
this module only resolves which partner a 4-digit code points to.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BusinessCodeAlreadyRedeemed,
    BusinessCodeNotFound,
    NumericCodeInvalid,
    PartnerCodeNotFound,
)
from app.models.base import utcnow
from app.models.business import Business
from app.models.business_code import BusinessCode
from app.services.numeric_codes import CodeType, normalize_numeric_code

KASSA_TYPE = CodeType.KASSA.value
PARTNER_TYPE = CodeType.PARTNER.value


def _require_code(raw: str | None, code_type: CodeType) -> str:
    """The canonical 4-digit form, or NumericCodeInvalid (400). Never a 500 for bad input."""
    code = normalize_numeric_code(raw, code_type)
    if code is None:
        raise NumericCodeInvalid()
    return code


async def redeem_kassa_code(db: AsyncSession, business_id: uuid.UUID, raw: str | None) -> BusinessCode:
    """Redeem a ``KASSA-XXXX`` code at the till of ``business_id``. One-shot.

    Raises:
        NumericCodeInvalid: not 4 digits after normalisation (400).
        BusinessCodeNotFound: no such kassa code in this business (404).
        BusinessCodeAlreadyRedeemed: it was redeemed before (409).
    """
    code = _require_code(raw, CodeType.KASSA)
    row = await db.scalar(
        select(BusinessCode)
        .where(
            BusinessCode.business_id == business_id,
            BusinessCode.code_type == KASSA_TYPE,
            BusinessCode.code == code,
        )
        .with_for_update()
    )
    if row is None:
        raise BusinessCodeNotFound()
    if row.redeemed_at is not None:
        raise BusinessCodeAlreadyRedeemed()
    row.redeemed_at = utcnow()
    await db.flush()
    return row


async def resolve_partner_code(db: AsyncSession, raw: str | None) -> Business:
    """The partner business that owns the ``PART-XXXX`` code. Raises NumericCodeInvalid (400) or PartnerCodeNotFound (400).

    The code is global (see the partial unique index), so at most one business matches.
    """
    code = _require_code(raw, CodeType.PARTNER)
    partner = await db.scalar(
        select(Business)
        .join(BusinessCode, BusinessCode.business_id == Business.id)
        .where(BusinessCode.code_type == PARTNER_TYPE, BusinessCode.code == code)
    )
    if partner is None or not partner.is_active:
        raise PartnerCodeNotFound()
    return partner
