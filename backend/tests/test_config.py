"""Tests for configuration validation and database URL normalization."""

import pytest

from app.core.config import ConfigurationError, Settings


def test_missing_database_url_raises_clear_error() -> None:
    settings = Settings(DATABASE_URL=None, REQUIRE_DB_ON_STARTUP=True)
    with pytest.raises(ConfigurationError) as exc_info:
        settings.validate_startup()
    assert "DATABASE_URL" in str(exc_info.value)


def test_effective_database_url_normalizes_postgres_scheme() -> None:
    settings = Settings(
        DATABASE_URL="postgres://user:pass@aws-0-us-east-1.pooler.supabase.com:6543/postgres"
    )
    assert settings.effective_database_url().startswith("postgresql+psycopg://")


def test_direct_database_url_falls_back_to_database_url() -> None:
    settings = Settings(
        DATABASE_URL="postgresql://user:pass@localhost:5432/swiftship",
        DIRECT_DATABASE_URL=None,
    )
    assert settings.effective_direct_database_url() == (
        "postgresql+psycopg://user:pass@localhost:5432/swiftship"
    )
