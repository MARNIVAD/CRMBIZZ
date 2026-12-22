import re
from typing import Annotated

from pydantic import BeforeValidator

MAX_LENGTH = 200

_TAG_RE = re.compile(r"<[^>]+>")


def sanitize_optional(value: str | None) -> str | None:
    """Sanitize an optional string; ``None`` stays ``None``."""
    if value is None:
        return None
    return sanitize_string(value)


def sanitize_string(value: str) -> str:
    """Clean a user-supplied string before it is stored.

    * removes HTML tags (``<script>...</script>`` leaves its text, the tags go);
    * removes SQL-sensitive sequences (``;``, ``--``, ``/*``, ``*/``);
    * trims whitespace and limits the length to ``MAX_LENGTH``.

    HTML escaping is deliberately NOT done here: the Mini App (React) escapes text on output, and Telegram messages
    are sent as plain text. Escaping on write would store ``Anna &amp; Co`` and corrupt CSV exports and messages.
    Parameters are always bound by SQLAlchemy, never concatenated, so SQL safety does not depend on this function.
    """
    if not value:
        return value
    value = _TAG_RE.sub("", value)
    for sequence in (";", "--", "/*", "*/"):
        value = value.replace(sequence, "")
    return value.strip()[:MAX_LENGTH]


def _sanitize_input(value: object) -> object:
    """Pydantic ``before`` hook: sanitize strings only; other types (UUID, int, datetime, enum) pass through."""
    if isinstance(value, str):
        return sanitize_string(value)
    return value


# A string field that is sanitized before validation (BeforeValidator runs first, so `max_length` and `min_length`
# see the cleaned value). Use it instead of `str` for every user-supplied text field in the request schemas.
SafeStr = Annotated[str, BeforeValidator(_sanitize_input)]
