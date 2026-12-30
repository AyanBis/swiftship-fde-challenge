"""Tests for health endpoints and consistent API error envelopes."""

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError


def test_root_health_returns_ok(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "SWIFTSHIP"
    assert body["environment"] == "test"
    assert "x-request-id" in response.headers


def test_v1_health_returns_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_db_health_when_unconfigured_returns_503(client: TestClient) -> None:
    response = client.get("/api/health/db")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unconfigured"
    assert body["database"] == "unconfigured"
    assert "DATABASE_URL" in body["detail"]


def test_db_health_when_connected_returns_200(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setattr(
        "app.api.routes.health.check_database_connectivity",
        lambda: (True, "Database connection healthy."),
    )
    response = client.get("/api/health/db")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"


def test_db_health_when_unreachable_returns_503(
    client: TestClient, monkeypatch
) -> None:
    def _raise_db_error():
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr(
        "app.api.routes.health.check_database_connectivity",
        _raise_db_error,
    )
    response = client.get("/api/health/db")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "error"
    assert body["database"] == "unreachable"


def test_404_uses_consistent_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "HTTP_404"
    assert "request_id" in body["error"]


def test_openapi_schema_available(client: TestClient) -> None:
    response = client.get("/api/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "SWIFTSHIP API"
    assert "/api/health" in schema["paths"]
    assert "/api/v1/health" in schema["paths"]
