"""Security, access control, and persistent storage tests for Phase 5."""

from fastapi import status
from fastapi.testclient import TestClient
import pytest

from app.core.config import ConfigurationError, Settings, get_settings
from app.core.exceptions import AppError
from app.database.session import get_db
from app.ingestion.parser import MAX_UPLOAD_BYTES, detect_and_parse_file
from app.ingestion.storage import VercelBlobStorage, get_storage_provider, sanitize_filename
from main import create_app


def test_sanitize_filename_prevents_path_traversal() -> None:
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("orders (1).csv") == "orders__1_.csv"


def test_vercel_without_blob_token_fails_closed() -> None:
    with pytest.raises(AppError) as exc_info:
        get_storage_provider(None, is_vercel=True)
    assert exc_info.value.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert exc_info.value.code == "PERSISTENT_STORAGE_UNCONFIGURED"


def test_vercel_blob_storage_uses_rest_api(monkeypatch: pytest.MonkeyPatch) -> None:
    class _MockResp:
        status_code = 200

        def json(self):
            return {"url": "https://blob.vercel-storage.com/swiftship/uploads/b/file.csv"}

    monkeypatch.setattr("app.ingestion.storage.httpx.put", lambda *a, **kw: _MockResp())
    provider = get_storage_provider("vercel_rw_test_token", is_vercel=True)
    assert isinstance(provider, VercelBlobStorage)
    artifact = provider.save(batch_key="ERP:123", filename="file.csv", content=b"a,b\n1,2\n")
    assert artifact.provider == "vercel_blob"
    assert artifact.uri.startswith("https://blob.vercel-storage.com/")


def test_admin_api_key_enforced_when_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADMIN_API_KEY", "secret-ops-key")
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as client:
        r_unauth = client.post("/api/v1/reconciliation/run", json={})
        assert r_unauth.status_code == 401
        assert r_unauth.json()["error"]["code"] == "UNAUTHORIZED"

        r_wrong = client.post(
            "/api/v1/reconciliation/run",
            json={},
            headers={"X-API-Key": "wrong"},
        )
        assert r_wrong.status_code == 401
    get_settings.cache_clear()


def test_production_fails_closed_without_admin_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    prod_settings = Settings(APP_ENV="production", ADMIN_API_KEY=None)
    with pytest.raises(ConfigurationError) as exc_info:
        prod_settings.validate_startup()
    assert "ADMIN_API_KEY" in str(exc_info.value)

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    get_settings.cache_clear()
    app = create_app()
    # Direct request without lifespan still fails closed with 503 AUTH_UNCONFIGURED
    client = TestClient(app)
    res = client.post("/api/v1/reconciliation/run", json={})
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "AUTH_UNCONFIGURED"
    get_settings.cache_clear()


def test_production_rejects_wildcard_cors() -> None:
    prod_settings = Settings(
        APP_ENV="production",
        ADMIN_API_KEY="valid-key",
        CORS_ORIGINS="*",
    )
    with pytest.raises(ConfigurationError):
        prod_settings.validate_startup()


def test_valid_admin_api_key_passes_auth_check(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADMIN_API_KEY", "valid-prod-key")
    get_settings.cache_clear()
    app = create_app()
    app.dependency_overrides[get_db] = lambda: iter([None])
    with TestClient(app) as client:
        # Empty file returns 400 EMPTY_FILE (proving X-API-Key passed auth!)
        res = client.post(
            "/api/v1/ingestion/upload",
            data={"source_system": "ERP_ORDERS"},
            files={"file": ("empty.csv", b"", "text/csv")},
            headers={"X-API-Key": "valid-prod-key"},
        )
        assert res.status_code == 400
        assert res.json()["error"]["code"] == "EMPTY_FILE"
    app.dependency_overrides.clear()
    get_settings.cache_clear()


def test_upload_over_4mb_rejected_for_vercel_limit() -> None:
    oversized = b"a" * (MAX_UPLOAD_BYTES + 1)
    with pytest.raises(AppError) as exc_info:
        detect_and_parse_file(
            filename="big.csv",
            content=oversized,
            source_system="ERP_ORDERS",
        )
    assert exc_info.value.status_code == status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    assert exc_info.value.code == "FILE_TOO_LARGE"
