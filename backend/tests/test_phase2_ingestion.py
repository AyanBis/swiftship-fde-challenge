"""Comprehensive PostgreSQL integration tests for Phase 2 ingestion engine."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.database.session import get_db
from app.models import (
    IngestionBatch,
    Invoice,
    Order,
    QuarantineRecord,
    RawRecord,
    TrackingEvent,
)
from app.seed.loader import reset_database_tables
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


def test_erp_csv_and_json_ingestion_and_mixed_dates(api_client) -> None:
    client, SessionLocal = api_client
    csv_body = (
        "source_order_id,tracking_number,carrier_code,customer_id,customer_tier,"
        "service_level,order_status,origin_code,destination_code,weight_kg,"
        "expected_shipping_cost,currency,promised_delivery_at\n"
        "ORD-P2-1,TRK-P2-1,fedex,CUST-1,ENTERPRISE,EXPRESS,DELIVERED,JFK,LAX,4.5,$42.50,USD,12/15/2026 14:30:00\n"
        "ORD-P2-2,TRK-P2-2,ups,CUST-2,STANDARD,GROUND,CREATED,ORD,DFW,2.0,18.25,usd,2026-12-16 09:00:00\n"
    ).encode("utf-8")

    res = client.post(
        "/api/v1/ingestion/upload",
        data={"source_system": "ERP_ORDERS"},
        files={"file": ("orders.csv", csv_body, "text/csv")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["is_duplicate_batch"] is False
    assert body["batch"]["file_format"] == "CSV"
    assert body["batch"]["status"] == "COMPLETED"
    assert body["batch"]["valid_records"] == 2

    # JSON array upload
    json_body = json.dumps(
        [
            {
                "source_order_id": "ORD-P2-3",
                "tracking_number": "TRK-P2-3",
                "carrier_code": "DHL",
                "customer_id": "CUST-3",
                "customer_tier": "ENTERPRISE",
                "service_level": "PRIORITY",
                "order_status": "DISPATCHED",
                "origin_code": "LAX",
                "destination_code": "SEA",
                "weight_kg": "5.0",
                "expected_shipping_cost": "50.00",
                "currency": "USD",
                "promised_delivery_at": "Tue, 15 Dec 2026 18:00:00 GMT",
            }
        ]
    ).encode("utf-8")
    res_json = client.post(
        "/api/v1/ingestion/upload",
        data={"source_system": "ERP_ORDERS"},
        files={"file": ("orders.json", json_body, "application/json")},
    )
    assert res_json.status_code == 200
    assert res_json.json()["batch"]["file_format"] == "JSON"
    assert res_json.json()["batch"]["valid_records"] == 1

    with SessionLocal() as db:
        assert db.scalar(select(func.count(Order.id))) == 3


def test_tracking_json_and_duplicate_webhooks(api_client) -> None:
    client, SessionLocal = api_client
    payload = {
        "events": [
            {
                "source_event_id": "EVT-P2-1",
                "carrier_code": "FEDEX",
                "tracking_number": "TRK-P2-99",
                "event_type": "PickedUp",
                "event_timestamp": "2026-12-10T10:00:00Z",
                "received_at": "2026-12-10T10:02:00Z",
            },
            {
                "source_event_id": "EVT-P2-1",
                "carrier_code": "FEDEX",
                "tracking_number": "TRK-P2-99",
                "event_type": "PickedUp",
                "event_timestamp": "2026-12-10T10:00:00Z",
                "received_at": "2026-12-10T10:02:00Z",
            },
        ]
    }
    res = client.post(
        "/api/v1/ingestion/batches",
        json={
            "source_system": "CARRIER_TRACKING",
            "file_name": "tracking.json",
            "records": payload["events"],
        },
    )
    assert res.status_code == 200
    batch = res.json()["batch"]
    assert batch["valid_records"] == 1
    assert batch["duplicate_records"] == 1

    with SessionLocal() as db:
        assert db.scalar(select(func.count(TrackingEvent.id))) == 1
        evt = db.scalar(select(TrackingEvent))
        assert evt is not None and evt.event_type == "PICKED_UP"


def test_billing_csv_json_non_usd_conversion_and_unsupported_currency(api_client) -> None:
    client, SessionLocal = api_client
    # Seed one order first so invoices can link
    client.post(
        "/api/v1/ingestion/batches",
        json={
            "source_system": "ERP_ORDERS",
            "file_name": "ord.json",
            "records": [
                {
                    "source_order_id": "ORD-FX-1",
                    "tracking_number": "TRK-FX-1",
                    "carrier_code": "FEDEX",
                    "customer_tier": "ENTERPRISE",
                    "order_status": "DELIVERED",
                    "weight_kg": "3.0",
                    "expected_shipping_cost": "33.04",
                    "currency": "USD",
                    "promised_delivery_at": "2026-12-10T12:00:00Z",
                }
            ],
        },
    )

    billing_csv = (
        "source_invoice_id,invoice_number,carrier_code,tracking_number,source_order_id,billed_amount,currency,invoice_date\n"
        "CINV-FX-EUR,INV-EUR-1,FEDEX,TRK-FX-1,ORD-FX-1,€100.00,EUR,2026-12-11T10:00:00Z\n"
        "CINV-FX-DUP,INV-EUR-2,FEDEX,TRK-FX-1,ORD-FX-1,$55.25,USD,2026-12-11T11:00:00Z\n"
        "CINV-FX-JPY,INV-JPY-1,FEDEX,TRK-FX-1,ORD-FX-1,1000,JPY,2026-12-11T12:00:00Z\n"
    ).encode("utf-8")

    res = client.post(
        "/api/v1/ingestion/upload",
        data={"source_system": "CARRIER_BILLING"},
        files={"file": ("billing.csv", billing_csv, "text/csv")},
    )
    assert res.status_code == 200
    batch = res.json()["batch"]
    assert batch["status"] == "COMPLETED_WITH_ERRORS"
    assert batch["valid_records"] == 2  # Both EUR and logical duplicate USD preserved!
    assert batch["quarantined_records"] == 1  # JPY quarantined

    with SessionLocal() as db:
        eur_inv = db.scalar(select(Invoice).where(Invoice.source_invoice_id == "CINV-FX-EUR"))
        assert eur_inv is not None
        assert eur_inv.original_currency == "EUR"
        assert eur_inv.original_billed_amount == Decimal("100.0000")
        assert eur_inv.fx_rate_used == Decimal("1.085000")
        assert eur_inv.billed_amount == Decimal("108.5000")
        assert eur_inv.currency == "USD"

        q_jpy = db.scalar(
            select(QuarantineRecord).where(QuarantineRecord.source_record_id == "CINV-FX-JPY")
        )
        assert q_jpy is not None
        assert q_jpy.failure_code == "UNSUPPORTED_CURRENCY"
        assert q_jpy.validation_stage == "CURRENCY_NORMALIZATION"


def test_malformed_files_rejected_cleanly(api_client) -> None:
    client, _ = api_client

    # Empty file
    r1 = client.post(
        "/api/v1/ingestion/upload",
        data={"source_system": "ERP_ORDERS"},
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert r1.status_code == 400
    assert r1.json()["error"]["code"] == "EMPTY_FILE"

    # Malformed JSON
    r2 = client.post(
        "/api/v1/ingestion/upload",
        data={"source_system": "CARRIER_TRACKING"},
        files={"file": ("bad.json", b"{not valid json", "application/json")},
    )
    assert r2.status_code == 400
    assert r2.json()["error"]["code"] == "MALFORMED_JSON"

    # Malformed CSV (column count mismatch)
    r3 = client.post(
        "/api/v1/ingestion/upload",
        data={"source_system": "ERP_ORDERS"},
        files={"file": ("bad.csv", b"a,b,c\n1,2\n", "text/csv")},
    )
    assert r3.status_code == 400
    assert r3.json()["error"]["code"] == "MALFORMED_CSV"


def test_duplicate_file_upload_and_query_endpoints(api_client) -> None:
    client, _ = api_client
    content = json.dumps(
        [
            {
                "source_order_id": "ORD-DUPFILE-1",
                "tracking_number": "TRK-DUPFILE-1",
                "carrier_code": "UPS",
                "customer_tier": "STANDARD",
                "order_status": "CREATED",
                "weight_kg": "2.5",
                "expected_shipping_cost": "15.00",
                "promised_delivery_at": "2026-12-12T12:00:00Z",
            },
            {
                # Partial batch failure: missing source_order_id and carrier_code
                "tracking_number": "TRK-BAD-MULTI",
                "weight_kg": "-5",
                "expected_shipping_cost": "10.00",
                "promised_delivery_at": "not-a-date",
            },
        ]
    ).encode("utf-8")

    r1 = client.post(
        "/api/v1/ingestion/upload",
        data={"source_system": "ERP_ORDERS"},
        files={"file": ("mixed.json", content, "application/json")},
    )
    assert r1.status_code == 200
    assert r1.json()["is_duplicate_batch"] is False
    batch_id = r1.json()["batch"]["id"]
    assert r1.json()["batch"]["valid_records"] == 1
    assert r1.json()["batch"]["quarantined_records"] == 1

    # Re-upload identical file
    r2 = client.post(
        "/api/v1/ingestion/upload",
        data={"source_system": "ERP_ORDERS"},
        files={"file": ("mixed_copy.json", content, "application/json")},
    )
    assert r2.status_code == 200
    assert r2.json()["is_duplicate_batch"] is True
    assert r2.json()["batch"]["id"] == batch_id

    # Query batch list, detail, records, quarantine, and health
    assert client.get("/api/v1/ingestion/batches").json()["total"] == 1
    assert client.get(f"/api/v1/ingestion/batches/{batch_id}").status_code == 200
    recs = client.get(f"/api/v1/ingestion/batches/{batch_id}/records").json()
    assert recs["total"] == 2
    q_res = client.get("/api/v1/ingestion/quarantine").json()
    assert q_res["total"] == 1
    assert len(q_res["items"][0]["errors_json"]) >= 2
    health = client.get("/api/v1/ingestion/health").json()
    assert health["status"] == "ok"
    assert health["total_quarantined_open"] == 1


def test_interrupted_batch_retry_resumes_safely(api_client) -> None:
    client, SessionLocal = api_client
    records = [
        {
            "source_order_id": "ORD-RETRY-1",
            "tracking_number": "TRK-RETRY-1",
            "carrier_code": "FEDEX",
            "customer_tier": "STANDARD",
            "order_status": "CREATED",
            "weight_kg": "2.0",
            "expected_shipping_cost": "14.00",
            "promised_delivery_at": "2026-12-12T12:00:00Z",
        },
        {
            "source_order_id": "ORD-RETRY-2",
            "tracking_number": "TRK-RETRY-2",
            "carrier_code": "FEDEX",
            "customer_tier": "STANDARD",
            "order_status": "CREATED",
            "weight_kg": "3.0",
            "expected_shipping_cost": "16.00",
            "promised_delivery_at": "2026-12-12T12:00:00Z",
        },
    ]
    raw_bytes = json.dumps(records, separators=(",", ":"), sort_keys=True).encode("utf-8")
    import hashlib

    file_sha = hashlib.sha256(raw_bytes).hexdigest()
    batch_key = f"ERP_ORDERS:{file_sha}"

    # Simulate an interrupted batch that processed only record 1 and stayed PENDING
    with SessionLocal() as db:
        batch = IngestionBatch(
            batch_key=batch_key,
            source_system="ERP_ORDERS",
            file_name="retry.json",
            file_sha256=file_sha,
            file_format="JSON",
            file_size_bytes=len(raw_bytes),
            status="PENDING",
            total_records=2,
            processed_records=1,
            valid_records=1,
            started_at=datetime.now(timezone.utc),
        )
        db.add(batch)
        db.flush()
        raw1 = RawRecord(
            batch_id=batch.id,
            source_system="ERP_ORDERS",
            source_record_id="ORD-RETRY-1",
            record_index=1,
            payload_hash="x" * 64,
            raw_payload=records[0],
            ingestion_status="ACCEPTED",
        )
        db.add(raw1)
        db.flush()
        db.add(
            Order(
                raw_record_id=raw1.id,
                source_order_id="ORD-RETRY-1",
                tracking_number="TRK-RETRY-1",
                carrier_code="FEDEX",
                customer_id="CUST-1",
                customer_tier="STANDARD",
                service_level="GROUND",
                order_status="CREATED",
                origin_code="JFK",
                destination_code="ORD",
                weight_kg=Decimal("2.000"),
                expected_shipping_cost=Decimal("14.0000"),
                currency="USD",
                original_currency="USD",
                original_expected_cost=Decimal("14.0000"),
                promised_delivery_at=datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc),
                source_updated_at=datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc),
            )
        )
        db.commit()

    # Re-submit identical payload -> should resume record 2 without duplicating record 1
    res = client.post(
        "/api/v1/ingestion/batches",
        json={
            "source_system": "ERP_ORDERS",
            "file_name": "retry.json",
            "records": records,
        },
    )
    assert res.status_code == 200
    assert res.json()["batch"]["status"] == "COMPLETED"
    assert res.json()["batch"]["processed_records"] == 2
    assert res.json()["batch"]["valid_records"] == 2

    with SessionLocal() as db:
        assert db.scalar(select(func.count(Order.id))) == 2


def test_concurrent_duplicate_submissions_safe(api_client) -> None:
    client, SessionLocal = api_client
    payload = {
        "source_system": "CARRIER_TRACKING",
        "file_name": "concurrent.json",
        "records": [
            {
                "source_event_id": "EVT-CONC-1",
                "carrier_code": "DHL",
                "tracking_number": "TRK-CONC-1",
                "event_type": "Delivered",
                "event_timestamp": "2026-12-10T10:00:00Z",
            }
        ],
    }

    def _submit():
        return client.post("/api/v1/ingestion/batches", json=payload)

    with ThreadPoolExecutor(max_workers=3) as pool:
        responses = list(pool.map(lambda _: _submit(), range(3)))

    assert all(r.status_code == 200 for r in responses)
    with SessionLocal() as db:
        assert db.scalar(select(func.count(TrackingEvent.id))) == 1
        assert db.scalar(select(func.count(IngestionBatch.id))) == 1
