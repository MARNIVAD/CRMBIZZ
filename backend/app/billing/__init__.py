"""Payment providers and the provider registry."""

from app.billing.bank_transfer import SberTransferProvider, VietnamTransferProvider
from app.billing.base import PaymentProvider, PaymentResult
from app.billing.cryptomus import CryptomusProvider
from app.billing.telegram_stars import TelegramStarsProvider
from app.models.invoice import Provider

_PROVIDERS: dict[Provider, type[PaymentProvider]] = {
    Provider.TELEGRAM_STARS: TelegramStarsProvider,
    Provider.CRYPTOMUS: CryptomusProvider,
    Provider.BANK_TRANSFER_SBER: SberTransferProvider,
    Provider.BANK_TRANSFER_VIETNAM: VietnamTransferProvider,
}


def get_provider(provider: Provider) -> PaymentProvider:
    """Instantiate the provider implementation for ``provider``."""
    return _PROVIDERS[provider]()


__all__ = ["PaymentProvider", "PaymentResult", "get_provider"]

