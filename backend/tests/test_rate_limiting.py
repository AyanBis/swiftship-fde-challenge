"""Isolated tests for sliding-window rate limiting, proxy trust, fail-closed policy, and auth attribution."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.core import security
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


def _fake_request(
    path: str = "/api/v1/reconciliation/run",
    host: str | None = "10.0.0.5",
    headers: dict[str, str] | None = None,
):
    return SimpleNamespace(
        url=SimpleNamespace(path=path),
        client=SimpleNamespace(host=host) if host is not None else None,
        headers=headers or {},
    )


def test_proxy_header_handling_ipv4_ipv6_and_malformed():
    req = _fake_request(
        host="127.0.0.1",
        headers={
            "x-forwarded-for": "1.2.3.4, 203.0.113.10",
            "x-real-ip": "203.0.113.20",
            "x-vercel-forwarded-for": "2001:db8::42",
        },
    )
    # Untrusted environment ignores all forwarded headers
    assert security.resolve_client_ip(req, trust_proxy=False, is_vercel=False) == "127.0.0.1"
    # Vercel honors X-Vercel-Forwarded-For (IPv6 validated)
    assert security.resolve_client_ip(req, trust_proxy=False, is_vercel=True) == "2001:db8::42"
    # Trusted non-Vercel proxy parses X-Forwarded-For from the right (closest hop), blocking left-most spoof
    assert security.resolve_client_ip(req, trust_proxy=True, is_vercel=False) == "203.0.113.10"

    # Malformed headers fall back safely to client host or 'unknown'
    bad_req = _fake_request(host=None, headers={"x-forwarded-for": "not-an-ip, <script>"})
    assert security.resolve_client_ip(bad_req, trust_proxy=True, is_vercel=False) == "unknown"


def test_sliding_window_prevents_boundary_burst_and_sets_retry_after(isolated_rate_db):
    # Window 0: 00:00:00 -> 10 requests at t=59s
    t_edge = datetime(2026, 12, 31, 12, 0, 59, tzinfo=timezone.utc)
    req = _fake_request(path="/api/v1/reconciliation/run", host="198.51.100.42")

    for _ in range(security.RATE_LIMIT_MAX_RECONCILE):
        security.enforce_rate_limit(req, now_utc=t_edge)

    # Window 1: t=61s (2 seconds later) -> weighted previous count is ~9.83, so 11th request MUST be blocked!
    with pytest.raises(AppError) as exc_info:
        security.enforce_rate_limit(req, now_utc=t_edge + timedelta(seconds=2))
    assert exc_info.value.status_code == 429
    assert exc_info.value.code == "RATE_LIMIT_EXCEEDED"
    assert exc_info.value.details["retry_after_seconds"] >= 1

    # After 2 full windows (>120s), counter resets cleanly
    security.enforce_rate_limit(req, now_utc=t_edge + timedelta(seconds=125))


def test_concurrent_rate_limit_requests(isolated_rate_db):
    t0 = datetime(2026, 12, 31, 12, 5, 10, tzinfo=timezone.utc)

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


def test_production_fails_closed_on_db_outage_timeout_and_missing_table_then_recovers(
    isolated_rate_db, monkeypatch: pytest.MonkeyPatch
):
    app = create_app()
    client = TestClient(app)
    headers = {"X-API-Key": "test-operator-secret"}

    # 1. Connection failure -> 503 RATE_LIMIT_UNAVAILABLE on mutation, 200 on public read
    def _conn_err(*_a, **_kw):
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr(security, "_check_db_rate_limit", _conn_err)
    r_mut = client.post("/api/v1/reconciliation/run", headers=headers)
    assert r_mut.status_code == 503
    assert r_mut.json()["error"]["code"] == "RATE_LIMIT_UNAVAILABLE"
    assert client.get("/api/health").status_code == 200

    # 2. Missing table (ProgrammingError) -> 503 RATE_LIMIT_UNAVAILABLE
    def _missing_tbl(*_a, **_kw):
        raise ProgrammingError("SELECT 1", {}, Exception("relation rate_limit_buckets does not exist"))

    monkeypatch.setattr(security, "_check_db_rate_limit", _missing_tbl)
    assert client.post("/api/v1/reconciliation/run", headers=headers).status_code == 503

    # 3. Recovery -> normal 200 OK
    monkeypatch.undo()
    assert client.post("/api/v1/reconciliation/run", headers=headers).status_code == 200


def test_bounded_bucket_cleanup_preserves_active_buckets(isolated_rate_db):
    now = datetime(2026, 12, 31, 13, 0, 0, tzinfo=timezone.utc)
    expired_time = now - timedelta(seconds=security.RATE_LIMIT_RETENTION_SECONDS + 120)

    with isolated_rate_db.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO rate_limit_buckets (bucket_key, window_start, request_count, prev_window_start, prev_count) "
                "VALUES ('expired-1', :exp, 5, NULL, 0), ('active-1', :act, 2, NULL, 0)"
            ),
            {"exp": expired_time, "act": now},
        )
        deleted = security.prune_expired_buckets(conn, now_utc=now, batch_limit=50)
        assert deleted == 1
        remaining = conn.execute(text("SELECT bucket_key FROM rate_limit_buckets")).scalars().all()
        assert remaining == ["active-1"]


def test_independent_app_instances_and_operator_attribution(isolated_rate_db):
    app_a = create_app()
    app_b = create_app()
    client_a = TestClient(app_a)
    client_b = TestClient(app_b)
    headers = {"X-API-Key": "test-operator-secret"}

    r_pub = client_a.get("/api/v1/auth/status")
    assert r_pub.status_code == 200
    assert r_pub.json() == {
        "mode": "public_viewer",
        "authenticated": False,
        "mutations_configured": True,
        "actor": None,
    }

    r_op = client_b.get("/api/v1/auth/status", headers=headers)
    assert r_op.status_code == 200
    body = r_op.json()
    assert body["mode"] == "operator"
    assert body["authenticated"] is True
    assert str(body["actor"]).startswith("operator:")
    assert "test-operator-secret" not in r_op.text

    for _ in range(5):
        assert client_a.post("/api/v1/reconciliation/run", headers=headers).status_code == 200
        assert client_b.post("/api/v1/reconciliation/run", headers=headers).status_code == 200

    blocked = client_b.post("/api/v1/reconciliation/run", headers=headers)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    assert "Retry-After" in blocked.headers
