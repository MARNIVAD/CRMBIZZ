"""Domain exceptions mapped to HTTP responses by a global handler in ``main.py``."""

from __future__ import annotations


class AppException(Exception):
    """Base class for all domain errors; carries an HTTP status and a machine code."""

    status_code: int = 500
    code: str = "app_error"
    default_detail: str = "Internal error"

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail or self.default_detail
        super().__init__(self.detail)


# --- Auth ---------------------------------------------------------------------
class InvalidTelegramAuth(AppException):
    """Telegram initData is missing, malformed, expired or has a bad signature."""

    status_code = 401
    code = "invalid_telegram_auth"
    default_detail = "Invalid Telegram authentication data"


class AdminForbidden(AppException):
    """Caller is not allowed to perform admin actions."""

    status_code = 403
    code = "admin_forbidden"
    default_detail = "Admin access required"


class UserNotRegistered(AppException):
    """Authenticated Telegram account has no ``users`` record yet."""

    status_code = 404
    code = "user_not_registered"
    default_detail = "User is not registered. Create a business first (POST /api/v1/businesses)"


class UserInactive(AppException):
    status_code = 403
    code = "user_inactive"
    default_detail = "User is deactivated"


class InsufficientRole(AppException):
    """Authenticated user does not have the role required by the endpoint."""

    status_code = 403
    code = "insufficient_role"
    default_detail = "Your role does not allow this action"


class RoleChangeNotAllowed(AppException):
    status_code = 409
    code = "role_change_not_allowed"
    default_detail = "Role change is not allowed for this user"


# --- Business -----------------------------------------------------------------
class BusinessNotFound(AppException):
    status_code = 404
    code = "business_not_found"
    default_detail = "Business not found"


class BusinessAlreadyExists(AppException):
    status_code = 409
    code = "business_already_exists"
    default_detail = "Business for this Telegram user already exists"


class BusinessInactive(AppException):
    status_code = 403
    code = "business_inactive"
    default_detail = "Business is deactivated"


class BusinessLimitExceeded(AppException):
    """Tariff limit (e.g. number of clients) has been reached."""

    status_code = 403
    code = "business_limit_exceeded"

    def __init__(self, tariff: str, limit: int, resource: str = "clients") -> None:
        self.tariff = tariff
        self.limit = limit
        super().__init__(f"Tariff '{tariff}' allows at most {limit} {resource}. Upgrade your plan.")


class InvalidReferralCode(AppException):
    status_code = 400
    code = "invalid_referral_code"
    default_detail = "Промокод не найден"


class ReferralCodeAlreadySet(AppException):
    """The business already has its referral code; it is set once and cannot change."""

    status_code = 409
    code = "referral_code_already_set"
    default_detail = "Промокод уже задан и не может быть изменен"


class ReferralCodeTaken(AppException):
    """Another business already uses this referral code."""

    status_code = 409
    code = "referral_code_taken"
    default_detail = "Этот промокод уже занят"


# --- Clients / triggers / campaigns -------------------------------------------
class ClientNotFound(AppException):
    status_code = 404
    code = "client_not_found"
    default_detail = "Client not found"


class ClientAlreadyExists(AppException):
    status_code = 409
    code = "client_already_exists"
    default_detail = "Client with this phone already exists"


class InvalidCsvFile(AppException):
    """The uploaded file can't be imported as a whole (not UTF-8, wrong header, too big...).

    Individual bad *rows* never raise this: they are skipped and reported.
    """

    status_code = 422
    code = "invalid_csv_file"
    default_detail = "Invalid CSV file"


class CsvFileTooLarge(AppException):
    status_code = 413
    code = "csv_file_too_large"
    default_detail = "CSV file is too large"


class InvalidPromoCode(AppException):
    """Promo code is unknown for this business or belongs to a different client."""

    status_code = 422
    code = "invalid_promo_code"
    default_detail = "Invalid promo code"


class QrRegistrationClosed(AppException):
    """Public QR registration is refused (tariff client limit reached).

    The message is deliberately generic: this endpoint is public and must not reveal the
    business's tariff or client count.
    """

    status_code = 403
    code = "qr_registration_closed"
    default_detail = "Registration is currently unavailable for this business"


class TriggerNotFound(AppException):
    status_code = 404
    code = "trigger_not_found"
    default_detail = "Trigger not found"


class InvalidTriggerConfig(AppException):
    status_code = 422
    code = "invalid_trigger_config"
    default_detail = "Invalid trigger configuration"


class CampaignNotFound(AppException):
    status_code = 404
    code = "campaign_not_found"
    default_detail = "Campaign not found"


class PromoCodeNotFound(AppException):
    """No sent message of this business carries the code (also: a code of another business)."""

    status_code = 404
    code = "promo_code_not_found"
    default_detail = "Promo code not found"


class PromoCodeAlreadyRedeemed(AppException):
    status_code = 409
    code = "promo_code_already_redeemed"
    default_detail = "Promo code has already been redeemed"


class NumericCodeInvalid(AppException):
    """The typed code is not exactly 4 digits (after removing a PART-/KASSA- prefix of the right type)."""

    status_code = 400
    code = "numeric_code_invalid"
    default_detail = "Код должен состоять из 4 цифр"


class BusinessCodeNotFound(AppException):
    """No such kassa code in this business (also: a code of another business, which looks the same)."""

    status_code = 404
    code = "business_code_not_found"
    default_detail = "Код не найден"


class BusinessCodeAlreadyRedeemed(AppException):
    status_code = 409
    code = "business_code_already_redeemed"
    default_detail = "Код уже погашен"


class PartnerCodeNotFound(AppException):
    """No active partner business owns this PART-XXXX code."""

    status_code = 400
    code = "partner_code_not_found"
    default_detail = "Партнёрский код не найден"


class ClientLimitReached(AppException):
    """The active client base has reached the limit: no new mass mailing and no new promo codes until the tariff is raised."""

    status_code = 409
    code = "client_limit_reached"
    default_detail = "Активная база достигла лимита. Перейдите в Тарифы, чтобы расширить базу."

    def __init__(self, limit: int, active: int) -> None:
        super().__init__(self.default_detail)
        self.limit = limit
        self.active = active


class TaskQueueUnavailable(AppException):
    """The Celery broker (Redis) can't be reached, so background work can't be started."""

    status_code = 503
    code = "task_queue_unavailable"
    default_detail = "Background task queue is unavailable, try again later"


class InvalidSegmentFilter(AppException):
    """The campaign's ``segment_filter`` has keys/values we don't understand.

    Refusing is deliberate: silently ignoring a filter would send the message to MORE people
    than the owner intended.
    """

    status_code = 422
    code = "invalid_segment_filter"
    default_detail = "Invalid segment_filter"


class InvalidCampaignState(AppException):
    status_code = 409
    code = "invalid_campaign_state"
    default_detail = "Campaign can't be modified in its current status"


# --- Billing ------------------------------------------------------------------
class InvoiceNotFound(AppException):
    status_code = 404
    code = "invoice_not_found"
    default_detail = "Invoice not found"


class InsufficientBalance(AppException):
    """Payout amount is larger than the reseller's available referral balance."""

    status_code = 422
    code = "insufficient_balance"
    default_detail = "Payout amount is larger than the available balance"


class InvalidInvoiceState(AppException):
    """Operation is not allowed for the invoice's current status."""

    status_code = 409
    code = "invalid_invoice_state"
    default_detail = "Operation is not allowed in the current invoice status"


class InvalidPaymentRequest(AppException):
    status_code = 400
    code = "invalid_payment_request"
    default_detail = "Invalid payment request"


class ProviderNotConfigured(AppException):
    """Provider credentials are missing in the environment."""

    status_code = 503
    code = "provider_not_configured"
    default_detail = "Payment provider is not configured"


class ProviderNotImplemented(AppException):
    """Provider is a stub that is not implemented yet."""

    status_code = 501
    code = "provider_not_implemented"
    default_detail = "Payment provider is not implemented yet"


class SubscriptionExpired(AppException):
    """The paid tariff has ended: the key actions are blocked until it is renewed."""

    status_code = 403
    code = "subscription_expired"
    default_detail = "Подписка истекла. Продлите тариф."


class InvalidPartnerPromo(AppException):
    """The partner promo code is unknown, or the partner is inactive."""

    status_code = 400
    code = "invalid_partner_promo"
    default_detail = "Промокод партнера не найден"


class PartnerPromoAlreadyUsed(AppException):
    """This business already used a partner promo code (the 10% discount is granted once)."""

    status_code = 409
    code = "partner_promo_already_used"
    default_detail = "Скидка по промокоду партнера уже использована"
