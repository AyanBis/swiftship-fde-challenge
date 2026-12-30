"""Security, access control, and persistent storage tests for Phase 5."""

from fastapi import status
from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.core.exceptions import AppError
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
