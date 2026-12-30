"""Isolated tests for serverless-aware rate limiting and auth status."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from app.core import security
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.database.session import reset_db_engine
from main import create_app

TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://swiftship:swiftship_local_dev@127.0.0.1:5432/swiftship_test",
)


@pytest.fixture()
def isolated_rate_db(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", TEST_DB_URL)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ADMIN_API_KEY", "test-operator-secret")
    monkeypatch.setenv("CORS_ORIGINS", "https://swiftship-fde-challenge.vercel.app")
    reset_db_engine()
    security._RATE_BUCKETS.clear()

    engine = create_engine(TEST_DB_URL)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM rate_limit_buckets"))
    yield engine
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM rate_limit_buckets"))
    engine.dispose()
    reset_db_engine()


def _fake_request(path: str = "/api/v1/reconciliation/run", host: str = "10.0.0.5", headers: dict[str, str] | None = None):
    return SimpleNamespace(
        url=SimpleNamespace(path=path),
        client=SimpleNamespace(host=host),
        headers=headers or {},
    )


def test_proxy_header_handling():
    req = _fake_request(
        host="127.0.0.1",
        headers={
            "x-forwarded-for": "203.0.113.10, 10.0.0.1",
            "x-real-ip": "203.0.113.20",
            "x-vercel-forwarded-for": "203.0.113.30",
        },
    )
    # Untrusted environment must ignore client-supplied forwarded headers
    assert security.resolve_client_ip(req, trust_proxy=False) == "127.0.0.1"
    # Trusted proxy honors X-Vercel-Forwarded-For first
    assert security.resolve_client_ip(req, trust_proxy=True) == "203.0.113.30"

    req_xff = _fake_request(host="127.0.0.1", headers={"x-forwarded-for": "198.51.100.7, 10.0.0.2"})
    assert security.resolve_client_ip(req_xff, trust_proxy=True) == "198.51.100.7"


def test_rate_limit_threshold_and_window_reset(isolated_rate_db):
    t0 = datetime(2026, 12, 31, 12, 0, 0, tzinfo=timezone.utc)
    req = _fake_request(path="/api/v1/reconciliation/run", host="198.51.100.42")

    for _ in range(security.RATE_LIMIT_MAX_RECONCILE):
        security.enforce_rate_limit(req, now_utc=t0)

    with pytest.raises(AppError) as exc_info:
        security.enforce_rate_limit(req, now_utc=t0 + timedelta(seconds=10))
    assert exc_info.value.status_code == 429
    assert exc_info.value.code == "RATE_LIMIT_EXCEEDED"

    # After 60-second window expires, counter resets cleanly
    security.enforce_rate_limit(req, now_utc=t0 + timedelta(seconds=61))


def test_concurrent_rate_limit_requests(isolated_rate_db):
    t0 = datetime(2026, 12, 31, 12, 5, 0, tzinfo=timezone.utc)

    def _hit(_: int) -> str:
        req = _fake_request(path="/api/v1/reconciliation/run", host="198.51.100.99")
        try:
            security.enforce_rate_limit(req, now_utc=t0)
            return "OK"
        except AppError as exc:
            return str(exc.status_code)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_hit, range(15)))

    assert results.count("OK") == security.RATE_LIMIT_MAX_RECONCILE
    assert results.count("429") == 5


def test_unavailable_rate_limit_store_falls_back_gracefully(isolated_rate_db, monkeypatch: pytest.MonkeyPatch):
    def _broken_db(*_args, **_kwargs):
        raise OperationalError("SELECT 1", {}, Exception("connection lost"))

    monkeypatch.setattr(security, "_check_db_rate_limit", _broken_db)
    req = _fake_request(path="/api/v1/reconciliation/run", host="203.0.113.55")

    for _ in range(security.RATE_LIMIT_MAX_RECONCILE):
        security.enforce_rate_limit(req)

    with pytest.raises(AppError) as exc_info:
        security.enforce_rate_limit(req)
    assert exc_info.value.status_code == 429


def test_independent_app_instances_share_rate_limit(isolated_rate_db):
    app_a = create_app()
    app_b = create_app()
    client_a = TestClient(app_a)
    client_b = TestClient(app_b)
    headers = {"X-API-Key": "test-operator-secret"}

    # Auth status never leaks ADMIN_API_KEY
    r_pub = client_a.get("/api/v1/auth/status")
    assert r_pub.status_code == 200
    assert r_pub.json() == {
        "mode": "public_viewer",
        "authenticated": False,
        "mutations_configured": True,
    }
    assert "test-operator-secret" not in r_pub.text

    r_op = client_b.get("/api/v1/auth/status", headers=headers)
    assert r_op.status_code == 200
    assert r_op.json()["mode"] == "operator"
    assert r_op.json()["authenticated"] is True

    # Hit /api/v1/reconciliation/run across two independent app instances (5 each = 10 allowed, 11th -> 429)
    for _ in range(5):
        assert client_a.post("/api/v1/reconciliation/run", headers=headers).status_code == 200
        assert client_b.post("/api/v1/reconciliation/run", headers=headers).status_code == 200

    blocked = client_b.post("/api/v1/reconciliation/run", headers=headers)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
