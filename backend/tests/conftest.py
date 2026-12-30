"""Pytest fixtures for SWIFTSHIP backend tests."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.database.session import reset_db_engine
from main import create_app


@pytest.fixture(autouse=True)
def _clean_env_and_caches(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DIRECT_DATABASE_URL", raising=False)
    monkeypatch.setenv("REQUIRE_DB_ON_STARTUP", "false")
    reset_db_engine()
    yield
    reset_db_engine()


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
