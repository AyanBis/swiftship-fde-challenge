"""Final acceptance matrix tests covering all 10 required verification scenarios."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.database.session import get_db
from app.models import IngestionBatch, Order, RawRecord, TrackingEvent
from app.seed.loader import reset_database_tables, seed_illustrative_policies
from main import create_app

TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://swiftship:swiftship_local_dev@127.0.0.1:5432/swiftship_test",
)


@pytest.fixture(scope="module")
def pg_engine():
    engine = create_engine(TEST_DB_URL, pool_size=5, max_overflow=5)
    yield engine
    engine.dispose()


@pytest.fixture()
def api_client(pg_engine, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", TEST_DB_URL)
    monkeypatch.setenv("APP_ENV", "test")
    get_settings.cache_clear()

    SessionLocal = sessionmaker(bind=pg_engine, autoflush=False, autocommit=False)
    with SessionLocal() as session:
        reset_database_tables(session)
        seed_illustrative_policies(session)
        session.commit()

    def _override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as client:
        yield client, SessionLocal
    app.dependency_overrides.clear()


def test_01_tracking_timestamps_extend_observation_window(api_client) -> None:
    client, SessionLocal = api_client
    base = datetime(2026, 12, 1, 8, 0, 0, tzinfo=timezone.utc)
    later_tracking = base + timedelta(days=14)

    with SessionLocal() as db:
        batch = IngestionBatch(
            batch_key="WIN_TEST",
            source_system="ERP_ORDERS",
            file_name="win.json",
            file_sha256="a" * 64,
            status="COMPLETED",
            started_at=base,
        )
        db.add(batch)
        db.flush()
        r1 = RawRecord(
            batch_id=batch.id,
            source_system="ERP_ORDERS",
            source_record_id="ORD-WIN-1",
            record_index=1,
            payload_hash="b" * 64,
            raw_payload={},
            ingestion_status="ACCEPTED",
        )
        r2 = RawRecord(
            batch_id=batch.id,
            source_system="CARRIER_TRACKING",
            source_record_id="EVT-WIN-1",
            record_index=2,
            payload_hash="c" * 64,
            raw_payload={},
            ingestion_status="ACCEPTED",
        )
        db.add_all([r1, r2])
        db.flush()
        o = Order(
            raw_record_id=r1.id,
            source_order_id="ORD-WIN-1",
            tracking_number="TRK-WIN-1",
            carrier_code="FEDEX",
            customer_id="C1",
            customer_tier="STANDARD",
            service_level="GROUND",
            order_status="DISPATCHED",
            origin_code="JFK",
            destination_code="LAX",
            weight_kg=Decimal("2.0"),
            expected_shipping_cost=Decimal("15.0000"),
            promised_delivery_at=base + timedelta(days=3),
            shipped_at=None,  # null shipped_at must not crash or shorten
            delivered_at=None,
            source_updated_at=base,
        )
        db.add(o)
        db.flush()
        db.add(
            TrackingEvent(
                raw_record_id=r2.id,
                order_id=o.id,
                carrier_code="FEDEX",
                source_event_id="EVT-WIN-1",
                tracking_number="TRK-WIN-1",
                event_type="IN_TRANSIT",
                event_timestamp=later_tracking,
                received_at=later_tracking,
            )
        )
        db.commit()

    summary = client.get("/api/v1/reconciliation/summary").json()
    win = summary["observation_window"]
    assert win["window_days"] == 14.0
    assert win["is_full_month"] is False
    assert set(win["sources_included"]) == {
        "ERP_ORDERS",
        "CARRIER_TRACKING",
        "CARRIER_BILLING",
    }


def test_02_empty_dataset_observation_window(api_client) -> None:
    client, _ = api_client
    summary = client.get("/api/v1/reconciliation/summary").json()
    win = summary["observation_window"]
    assert win["start_at"] is None
    assert win["end_at"] is None
    assert win["window_days"] == 0.0
    assert win["is_full_month"] is False


def test_03_one_time_recovery_vs_recurring_sla_distinction(api_client) -> None:
    client, _ = api_client
    client.post(
        "/api/v1/ingestion/batches",
        json={
            "source_system": "ERP_ORDERS",
            "file_name": "ord.json",
            "records": [
                {
                    "source_order_id": "ORD-DIST-1",
                    "tracking_number": "TRK-DIST-1",
                    "carrier_code": "FEDEX",
                    "customer_tier": "ENTERPRISE",
                    "order_status": "DELIVERED",
                    "weight_kg": "2.0",
                    "expected_shipping_cost": "31.3600",
                    "promised_delivery_at": "2026-12-02T10:00:00Z",
                    "delivered_at": "2026-12-03T10:00:00Z",
                }
            ],
        },
    )
    client.post(
        "/api/v1/ingestion/batches",
        json={
            "source_system": "CARRIER_BILLING",
            "file_name": "bill.json",
            "records": [
                {
                    "source_invoice_id": "CINV-DIST-1",
                    "invoice_number": "INV-DIST-1",
                    "carrier_code": "FEDEX",
                    "tracking_number": "TRK-DIST-1",
                    "source_order_id": "ORD-DIST-1",
                    "billed_amount": "41.3600",
                    "invoice_date": "2026-12-04T10:00:00Z",
                }
            ],
        },
    )
    client.post(
        "/api/v1/reconciliation/run",
        json={"reference_time": "2026-12-05T00:00:00Z"},
    )
    summary = client.get("/api/v1/reconciliation/summary").json()
    dist = summary["financial_distinction"]
    assert dist["historical_disputed_billing_usd"] == "10.0000"
    assert dist["potential_ap_recovery_usd"] == "10.0000"
    assert dist["sla_penalty_exposure_usd"] == "50.0000"
    assert dist["monthly_projection_supported"] is False


def test_04_resolved_vs_unresolved_control_tower_exposure(api_client) -> None:
    client, _ = api_client
    client.post(
        "/api/v1/ingestion/batches",
        json={
            "source_system": "CARRIER_BILLING",
            "file_name": "orphan.json",
            "records": [
                {
                    "source_invoice_id": "CINV-RES-1",
                    "invoice_number": "INV-RES-1",
                    "carrier_code": "UPS",
                    "tracking_number": "TRK-RES-ORPHAN",
                    "billed_amount": "42.0000",
                    "invoice_date": "2026-12-04T10:00:00Z",
                }
            ],
        },
    )
    client.post(
        "/api/v1/reconciliation/run",
        json={"reference_time": "2026-12-05T00:00:00Z"},
    )
    ct1 = client.get("/api/v1/diagnostics/control-tower").json()
    assert ct1["cumulative_identified_exposure_usd"] == "42.0000"
    assert ct1["outstanding_unresolved_exposure_usd"] == "42.0000"
    assert ct1["resolved_exposure_usd"] == "0.0000"

    exc_id = client.get("/api/v1/reconciliation/exceptions").json()["items"][0]["id"]
    client.patch(
        f"/api/v1/reconciliation/exceptions/{exc_id}/status",
        json={"status": "RESOLVED"},
    )

    ct2 = client.get("/api/v1/diagnostics/control-tower").json()
    assert ct2["cumulative_identified_exposure_usd"] == "42.0000"
    assert ct2["outstanding_unresolved_exposure_usd"] == "0.0000"
    assert ct2["resolved_exposure_usd"] == "42.0000"


def test_05_repeated_ingestion_and_quarantine_rate_no_double_count(api_client) -> None:
    client, _ = api_client
    csv_bytes = (
        "source_order_id,tracking_number,carrier_code,weight_kg,expected_shipping_cost,promised_delivery_at\n"
        "ORD-Q1,TRK-Q1,FEDEX,2.0,15.00,2026-12-10T10:00:00Z\n"
        "ORD-Q2,TRK-Q2,FEDEX,2.0,15.00,not-a-date\n"
    ).encode("utf-8")

    client.post(
        "/api/v1/ingestion/upload",
        data={"source_system": "ERP_ORDERS"},
        files={"file": ("q.csv", csv_bytes, "text/csv")},
    )
    client.post(
        "/api/v1/ingestion/upload",
        data={"source_system": "ERP_ORDERS"},
        files={"file": ("q.csv", csv_bytes, "text/csv")},
    )
    ct = client.get("/api/v1/diagnostics/control-tower").json()
    assert ct["total_source_rows"] == 2
    assert ct["total_quarantined_rows"] == 1
    assert ct["quarantine_rate_pct"] == "50.00"


def test_06_missing_required_columns_and_07_unexpected_event_types_and_08_unsupported_currency(
    api_client,
) -> None:
    client, _ = api_client

    # 6. Missing required column (no weight_kg, no promised_delivery_at)
    csv_missing = b"source_order_id,carrier_code,expected_shipping_cost\nORD-M1,FEDEX,10.00\n"
    client.post(
        "/api/v1/ingestion/upload",
        data={"source_system": "ERP_ORDERS"},
        files={"file": ("missing_cols.csv", csv_missing, "text/csv")},
    )

    # 7. Unexpected event type
    client.post(
        "/api/v1/ingestion/batches",
        json={
            "source_system": "CARRIER_TRACKING",
            "file_name": "bad_evt.json",
            "records": [
                {
                    "source_event_id": "EVT-BAD-TYPE",
                    "carrier_code": "DHL",
                    "tracking_number": "TRK-BT-1",
                    "event_type": "CUSTOM_UNKNOWN_SCAN",
                    "event_timestamp": "2026-12-05T10:00:00Z",
                }
            ],
        },
    )

    # 8. Unsupported currency
    client.post(
        "/api/v1/ingestion/batches",
        json={
            "source_system": "CARRIER_BILLING",
            "file_name": "bad_ccy.json",
            "records": [
                {
                    "source_invoice_id": "CINV-BAD-JPY",
                    "carrier_code": "UPS",
                    "tracking_number": "TRK-JPY-1",
                    "billed_amount": "5000",
                    "currency": "JPY",
                    "invoice_date": "2026-12-05T10:00:00Z",
                }
            ],
        },
    )

    drift = client.get("/api/v1/diagnostics/drift").json()
    drift_types = {f["drift_type"] for f in drift["findings"]}
    assert "MISSING_REQUIRED_COLUMNS" in drift_types
    assert "QUARANTINE_INVALID_ENUM" in drift_types
    assert "QUARANTINE_UNSUPPORTED_CURRENCY" in drift_types


def test_09_concurrent_ingestion_idempotency(api_client) -> None:
    client, SessionLocal = api_client
    payload = {
        "source_system": "ERP_ORDERS",
        "file_name": "conc_ord.json",
        "records": [
            {
                "source_order_id": "ORD-CONC-9",
                "tracking_number": "TRK-CONC-9",
                "carrier_code": "UPS",
                "weight_kg": "3.0",
                "expected_shipping_cost": "18.00",
                "promised_delivery_at": "2026-12-10T10:00:00Z",
            }
        ],
    }

    with ThreadPoolExecutor(max_workers=3) as pool:
        resps = list(
            pool.map(
                lambda _: client.post("/api/v1/ingestion/batches", json=payload),
                range(3),
            )
        )
    assert all(r.status_code == 200 for r in resps)
    with SessionLocal() as db:
        assert db.scalar(select(func.count(Order.id))) == 1
        assert db.scalar(select(func.count(IngestionBatch.id))) == 1


def test_10_unauthorized_public_mutation_rejected_while_read_allowed(
    api_client, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = api_client
    monkeypatch.setenv("ADMIN_API_KEY", "prod-secret-key")
    get_settings.cache_clear()

    # Public read-only summary works without API key
    r_read = client.get("/api/v1/reconciliation/summary")
    assert r_read.status_code == 200

    # Public unauthenticated mutation is rejected
    r_mut = client.post("/api/v1/reconciliation/run", json={})
    assert r_mut.status_code == 401
    assert r_mut.json()["error"]["code"] == "UNAUTHORIZED"
    get_settings.cache_clear()
