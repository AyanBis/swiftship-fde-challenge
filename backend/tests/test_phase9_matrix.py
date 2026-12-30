"""Phase 9 scenario matrix tests: exact 48h boundary, tolerance, missing policy, drift, empty DB."""

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.database.session import get_db
from app.models import IngestionBatch, Invoice, Order, RawRecord, TrackingEvent
from app.seed.loader import reset_database_tables, seed_illustrative_policies
from main import create_app

TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://swiftship:swiftship_local_dev@127.0.0.1:5432/swiftship_test",
)


@pytest.fixture(scope="module")
def pg_engine():
    engine = create_engine(TEST_DB_URL)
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


def test_empty_dashboard_and_control_tower(api_client) -> None:
    client, _ = api_client
    summary = client.get("/api/v1/reconciliation/summary").json()
    assert summary["total_exceptions"] == 0
    assert summary["total_exposure_usd"] == "0.0000"
    assert summary["sla_breach_rate_pct"] == "0.00"

    ct = client.get("/api/v1/diagnostics/control-tower").json()
    assert set(ct["stale_feeds"]) == {"ERP_ORDERS", "CARRIER_TRACKING", "CARRIER_BILLING"}


def test_invalid_utf8_encoding_rejected(api_client) -> None:
    client, _ = api_client
    res = client.post(
        "/api/v1/ingestion/upload",
        data={"source_system": "ERP_ORDERS"},
        files={"file": ("bad_enc.csv", b"\xff\xfe\x00\x00", "text/csv")},
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_ENCODING"


def test_stalled_exact_48h_vs_over_48h_and_within_tolerance_and_missing_policy(
    api_client,
) -> None:
    client, SessionLocal = api_client
    base = datetime(2026, 12, 1, 8, 0, 0, tzinfo=timezone.utc)

    with SessionLocal() as db:
        batch = IngestionBatch(
            batch_key="MATRIX_P9",
            source_system="ERP_ORDERS",
            file_name="p9.json",
            file_sha256="9" * 64,
            status="COMPLETED",
            started_at=base,
        )
        db.add(batch)
        db.flush()

        def _raw(idx: int, sid: str) -> RawRecord:
            r = RawRecord(
                batch_id=batch.id,
                source_system="ERP_ORDERS",
                source_record_id=sid,
                record_index=idx,
                payload_hash="8" * 64,
                raw_payload={},
                ingestion_status="ACCEPTED",
            )
            db.add(r)
            db.flush()
            return r

        # 1. Exactly 48h since last event -> NOT stalled
        o_exact48 = Order(
            raw_record_id=_raw(1, "ORD-EXACT-48").id,
            source_order_id="ORD-EXACT-48",
            tracking_number="TRK-EXACT-48",
            carrier_code="FEDEX",
            customer_id="C1",
            customer_tier="STANDARD",
            service_level="GROUND",
            order_status="DISPATCHED",
            origin_code="JFK",
            destination_code="LAX",
            weight_kg=Decimal("5.0"),
            expected_shipping_cost=Decimal("17.8750"),
            promised_delivery_at=base + timedelta(hours=96),
            source_updated_at=base,
        )
        # 2. 48h + 1s since last event -> STALLED
        o_over48 = Order(
            raw_record_id=_raw(2, "ORD-OVER-48").id,
            source_order_id="ORD-OVER-48",
            tracking_number="TRK-OVER-48",
            carrier_code="FEDEX",
            customer_id="C2",
            customer_tier="STANDARD",
            service_level="GROUND",
            order_status="DISPATCHED",
            origin_code="JFK",
            destination_code="LAX",
            weight_kg=Decimal("5.0"),
            expected_shipping_cost=Decimal("17.8750"),
            promised_delivery_at=base + timedelta(hours=96),
            source_updated_at=base,
        )
        # 3. Delivered on time & invoice within $2.00 tolerance -> NO exception
        o_tol = Order(
            raw_record_id=_raw(3, "ORD-TOL-OK").id,
            source_order_id="ORD-TOL-OK",
            tracking_number="TRK-TOL-OK",
            carrier_code="FEDEX",
            customer_id="C3",
            customer_tier="STANDARD",
            service_level="GROUND",
            order_status="DELIVERED",
            origin_code="JFK",
            destination_code="LAX",
            weight_kg=Decimal("5.0"),
            expected_shipping_cost=Decimal("17.8750"),
            promised_delivery_at=base + timedelta(hours=72),
            delivered_at=base + timedelta(hours=40),
            source_updated_at=base + timedelta(hours=40),
        )
        # 4. Unknown carrier (missing policy) -> no crash
        o_nopol = Order(
            raw_record_id=_raw(4, "ORD-NO-POL").id,
            source_order_id="ORD-NO-POL",
            tracking_number="TRK-NO-POL",
            carrier_code="UNKNOWN_CARRIER",
            customer_id="C4",
            customer_tier="STANDARD",
            service_level="GROUND",
            order_status="DELIVERED",
            origin_code="JFK",
            destination_code="LAX",
            weight_kg=Decimal("5.0"),
            expected_shipping_cost=Decimal("20.0000"),
            promised_delivery_at=base + timedelta(hours=72),
            delivered_at=base + timedelta(hours=40),
            source_updated_at=base + timedelta(hours=40),
        )
        db.add_all([o_exact48, o_over48, o_tol, o_nopol])
        db.flush()

        ref_time = base + timedelta(hours=50)
        db.add_all(
            [
                TrackingEvent(
                    raw_record_id=_raw(5, "E48").id,
                    order_id=o_exact48.id,
                    carrier_code="FEDEX",
                    source_event_id="E48",
                    tracking_number="TRK-EXACT-48",
                    event_type="IN_TRANSIT",
                    event_timestamp=ref_time - timedelta(hours=48),
                    received_at=ref_time - timedelta(hours=48),
                ),
                TrackingEvent(
                    raw_record_id=_raw(6, "E49").id,
                    order_id=o_over48.id,
                    carrier_code="FEDEX",
                    source_event_id="E49",
                    tracking_number="TRK-OVER-48",
                    event_type="IN_TRANSIT",
                    event_timestamp=ref_time - timedelta(hours=48, seconds=1),
                    received_at=ref_time - timedelta(hours=48),
                ),
                Invoice(
                    raw_record_id=_raw(7, "I-TOL").id,
                    order_id=o_tol.id,
                    carrier_code="FEDEX",
                    source_invoice_id="I-TOL",
                    invoice_number="INV-TOL",
                    tracking_number="TRK-TOL-OK",
                    billed_amount=Decimal("19.5000"),  # +1.6250 <= 2.0000 tolerance
                    base_charge=Decimal("19.5000"),
                    invoice_date=base + timedelta(days=2),
                ),
                Invoice(
                    raw_record_id=_raw(8, "I-NOPOL").id,
                    order_id=o_nopol.id,
                    carrier_code="UNKNOWN_CARRIER",
                    source_invoice_id="I-NOPOL",
                    invoice_number="INV-NOPOL",
                    tracking_number="TRK-NO-POL",
                    billed_amount=Decimal("25.0000"),
                    base_charge=Decimal("25.0000"),
                    invoice_date=base + timedelta(days=2),
                ),
            ]
        )
        db.commit()

    ref_time = base + timedelta(hours=50)
    client.post("/api/v1/reconciliation/run", json={"reference_time": ref_time.isoformat()})
    excs = client.get("/api/v1/reconciliation/exceptions").json()["items"]
    keys = {e["exception_key"] for e in excs}
    assert keys == {"STALLED_SHIPMENT:ORD-OVER-48"}

    # Combined filters & pagination
    filtered = client.get(
        "/api/v1/reconciliation/exceptions",
        params={"carrier_code": "FEDEX", "customer_tier": "STANDARD", "limit": 1, "offset": 0},
    ).json()
    assert filtered["total"] == 1
    assert len(filtered["items"]) == 1


def test_data_contract_drift_detects_unexpected_columns(api_client) -> None:
    client, _ = api_client
    csv_renamed = (
        "source_order_id,tracking_number,carrier_code,customer_tier,order_status,"
        "weight_kg,expected_shipping_cost,promised_delivery_at,legacy_extra_col\n"
        "ORD-DRIFT-1,TRK-DRIFT-1,FEDEX,STANDARD,CREATED,2.0,15.00,2026-12-12T10:00:00Z,foo\n"
    ).encode("utf-8")
    res = client.post(
        "/api/v1/ingestion/upload",
        data={"source_system": "ERP_ORDERS"},
        files={"file": ("drift.csv", csv_renamed, "text/csv")},
    )
    assert res.status_code == 200

    drift = client.get("/api/v1/diagnostics/drift").json()
    assert drift["total_drift_signals"] >= 1
    col_findings = [
        f for f in drift["findings"] if f["drift_type"] == "UNEXPECTED_OR_RENAMED_COLUMNS"
    ]
    assert len(col_findings) == 1
    assert "legacy_extra_col" in col_findings[0]["columns"]
