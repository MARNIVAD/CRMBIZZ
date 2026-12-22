"""Input sanitization: HTML tags and SQL-sensitive sequences are stripped before validation (XSS / injection).

Pure functions and the Pydantic schemas: no database needed.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.client import ClientCreate, ClientUpdate
from app.services.sanitize import sanitize_optional, sanitize_string


def test_sanitize_removes_script_tag() -> None:
    assert sanitize_string("<script>alert('xss')</script>") == "alert('xss')"


def test_sanitize_strips_html_tags() -> None:
    result = sanitize_string("<b>bold</b>")
    assert "<b>" not in result
    assert result == "bold"


def test_sanitize_removes_semicolon() -> None:
    assert ";" not in sanitize_string("test; DROP TABLE users;")


def test_sanitize_limits_length() -> None:
    assert len(sanitize_string("a" * 500)) == 200


def test_sanitize_preserves_normal_text() -> None:
    assert sanitize_string("Иван Иванов") == "Иван Иванов"


def test_sanitize_handles_none_like() -> None:
    assert sanitize_string("") == ""


def test_sanitize_keeps_ampersand_and_quotes_intact() -> None:
    """Output escaping is the client's job: the stored value must read as the user typed it."""
    assert sanitize_string("Anna & Co") == "Anna & Co"
    assert sanitize_string("O'Brien") == "O'Brien"


def test_sanitize_removes_sql_comment_markers() -> None:
    assert "--" not in sanitize_string("name -- comment")
    assert "/*" not in sanitize_string("name /* x */")


def test_sanitize_optional_keeps_none() -> None:
    assert sanitize_optional(None) is None


def test_sanitize_optional_sanitizes_text() -> None:
    assert sanitize_optional("<i>Анна</i>") == "Анна"


def test_client_create_sanitizes_name_on_input() -> None:
    client = ClientCreate(first_name="<script>alert('xss')</script>Анна", last_name="<b>Иванова</b>")
    assert client.first_name == "alert('xss')Анна"
    assert client.last_name == "Иванова"


def test_client_update_sanitizes_optional_fields() -> None:
    update = ClientUpdate(telegram_username="<img src=x>user")
    assert update.telegram_username == "user"


def test_client_create_refuses_a_name_that_is_only_markup() -> None:
    """A name that is only markup becomes empty, and the min_length rule refuses it."""
    with pytest.raises(ValidationError):
        ClientCreate(first_name="<b></b>")


def test_phone_validation_still_applies() -> None:
    """phone is not sanitized (its own validator checks the format); a non-numeric phone is still refused."""
    with pytest.raises(ValidationError):
        ClientCreate(first_name="Анна", phone="abc")
