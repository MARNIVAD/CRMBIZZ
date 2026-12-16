"""Random human-friendly codes (referral codes, client promo codes)."""

from __future__ import annotations

import secrets

# No 0/O/1/I/L to keep codes easy to read and type.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def random_digits_and_letters(length: int) -> str:
    """Alias kept for readability at call sites that want "a short human code" (same alphabet)."""
    return random_code(length)


def random_code(length: int) -> str:
    """Cryptographically secure random code of ``length`` characters."""
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(length))
