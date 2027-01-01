"""4-digit business codes: ``PART-XXXX`` (partner code of a business) and ``KASSA-XXXX`` (client code for the till).

The user types only the 4 digits. The prefix is added only when a code is shown, never typed. A pasted or typed
prefix (``PART-``, ``kassa-``, with or without spaces and hyphens) is stripped, but what remains must be exactly 4
digits: anything else is refused.
"""

from __future__ import annotations

import re
import secrets
from enum import Enum

NUMERIC_CODE_LENGTH = 4
_NUMERIC_CODE = re.compile(r"^[0-9]{4}$")
_PREFIX = re.compile(r"^(PART|KASSA)", re.IGNORECASE)


class CodeType(str, Enum):
    """Which kind of code this is. Stored in ``business_codes.code_type``."""

    PARTNER = "partner"
    KASSA = "kassa"

    @property
    def prefix(self) -> str:
        """The display prefix: ``PART`` or ``KASSA``."""
        return "PART" if self is CodeType.PARTNER else "KASSA"

    def display(self, code: str) -> str:
        """``1234`` -> ``PART-1234`` / ``KASSA-1234``. The only place the prefix is added."""
        return f"{self.prefix}-{code}"


def normalize_numeric_code(raw: str | None, code_type: CodeType) -> str | None:
    """Canonical 4-digit form of user input, or ``None`` when it is not a valid code.

    Steps: trim; remove spaces and hyphens; strip a leading ``PART``/``KASSA`` of the matching type (case-insensitive,
    so ``part-1234`` works); whatever remains must be exactly 4 digits. The prefix of the *other* type is not stripped,
    so ``KASSA-1234`` on a partner screen is refused, not silently accepted as a partner code.
    """
    if raw is None:
        return None
    value = re.sub(r"[\s\-]", "", raw.strip())
    expected = code_type.prefix
    if value[: len(expected)].upper() == expected:
        value = value[len(expected) :]
    return value if _NUMERIC_CODE.match(value) else None


def random_numeric_code() -> str:
    """A random 4-digit code, ``0000`` to ``9999``, from a cryptographically secure source."""
    return f"{secrets.randbelow(10**NUMERIC_CODE_LENGTH):0{NUMERIC_CODE_LENGTH}d}"
