"""Import all models so that ``Base.metadata`` is complete (needed by Alembic)."""

from app.models.base import Base
from app.models.business import Business, Tariff
from app.models.business_code import BusinessCode
from app.models.click_tracking import ClickSource, ClickTracking
from app.models.campaign import Campaign, CampaignStatus
from app.models.client import Client, ClientStatus
from app.models.invoice import Invoice, InvoiceStatus, Provider
from app.models.message_log import MessageLog, MessageStatus, SourceType
from app.models.payout_request import PayoutRequest, PayoutStatus
from app.models.referral_reward import ReferralReward, RewardStatus, RewardType
from app.models.return_event import ReturnEvent, ReturnSource
from app.models.trigger import Trigger, TriggerType
from app.models.user import User, UserRole

__all__ = [
    "Base",
    "Business",
    "BusinessCode",
    "Tariff",
    "ClickSource",
    "ClickTracking",
    "Campaign",
    "CampaignStatus",
    "Client",
    "ClientStatus",
    "Invoice",
    "InvoiceStatus",
    "Provider",
    "MessageLog",
    "MessageStatus",
    "SourceType",
    "PayoutRequest",
    "PayoutStatus",
    "ReferralReward",
    "RewardStatus",
    "RewardType",
    "ReturnEvent",
    "ReturnSource",
    "Trigger",
    "TriggerType",
    "User",
    "UserRole",
]

