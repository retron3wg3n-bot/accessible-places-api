"""Tests for the settings."""

import pytest

from app.config import Settings


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
def test_database_url_always_uses_psycopg(scheme):
    settings = Settings(_env_file=None, database_url=f"{scheme}://u:p@host/db?sslmode=require")

    assert settings.database_url == "postgresql+psycopg://u:p@host/db?sslmode=require"
