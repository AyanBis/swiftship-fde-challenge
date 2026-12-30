"""Comprehensive PostgreSQL integration tests for Phase 3 reconciliation engine."""

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.database.session import get_db
from app.models import (
    AuditLog,
    FinancialImpact,
    IngestionBatch,
    Invoice,
    Order,
    RawRecord,
    ReconciliationException,
    ReconciliationRun,
    TrackingEvent,
)
from app.seed.generator import generate_synthetic_dataset
from app.seed.loader import load_seed_dataset, reset_database_tables, seed_illustrative_policies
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


def test_full_synthetic_reconciliation_idempotency_and_ranking(
    api_client, tmp_path: Path
) -> None:
    client, SessionLocal = api_client
    seed_dir = tmp_path / "seed_p3"
    generate_synthetic_dataset(seed_dir)
    with SessionLocal() as db:
        load_seed_dataset(db, seed_dir)
        db.commit()

    ref_time = "2026-12-10T00:00:00Z"
    res1 = client.post("/api/v1/reconciliation/run", json={"reference_time": ref_time})
    assert res1.status_code == 200
    run1 = res1.json()
    assert run1["status"] == "COMPLETED"
    assert run1["orders_evaluated"] == 100
    assert run1["exceptions_created"] > 0
    assert run1["exceptions_existing"] == 0

    # Idempotent rerun: 0 new exceptions created
    res2 = client.post("/api/v1/reconciliation/run", json={"reference_time": ref_time})
    assert res2.status_code == 200
    run2 = res2.json()
    assert run2["exceptions_created"] == 0
    assert run2["exceptions_existing"] == run1["exceptions_created"]
    assert run2["total_exposure_usd"] == run1["total_exposure_usd"]

    # Summary & top 3 corrective actions
    summary = client.get("/api/v1/reconciliation/summary").json()
    assert Decimal(summary["total_exposure_usd"]) == Decimal(run1["total_exposure_usd"])
    assert len(summary["by_category"]) == 4
    assert len(summary["by_carrier"]) == 3
    assert len(summary["top_three_actions"]) == 3
    top1, top2, top3 = summary["top_three_actions"]
    assert Decimal(top1["amount_usd"]) >= Decimal(top2["amount_usd"]) >= Decimal(top3["amount_usd"])

    # List & detail endpoints
    exc_list = client.get(
        "/api/v1/reconciliation/exceptions",
        params={"exception_category": "BILLING_OVERCHARGE", "limit": 10},
    ).json()
    assert exc_list["total"] == 13  # 8 overcharges + 3 cancelled + 2 duplicate
    first_id = exc_list["items"][0]["id"]
    detail = client.get(f"/api/v1/reconciliation/exceptions/{first_id}").json()
    assert detail["order_snapshot"] is not None
    assert len(detail["invoice_snapshots"]) >= 1


def test_out_of_order_events_sla_and_stalled_boundary(api_client) -> None:
    client, SessionLocal = api_client
    base = datetime(2026, 12, 1, 8, 0, 0, tzinfo=timezone.utc)

    with SessionLocal() as db:
        batch = IngestionBatch(
            batch_key="TEST_P3_OOO",
            source_system="ERP_ORDERS",
            file_name="ooo.json",
            file_sha256="1" * 64,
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
                payload_hash="2" * 64,
                raw_payload={},
                ingestion_status="ACCEPTED",
            )
            db.add(r)
            db.flush()
            return r

        # 1. Delivered on time, but DELIVERED webhook arrived before IN_TRANSIT
        o1 = Order(
            raw_record_id=_raw(1, "ORD-OOO-1").id,
            source_order_id="ORD-OOO-1",
            tracking_number="TRK-OOO-1",
            carrier_code="FEDEX",
            customer_id="C1",
            customer_tier="ENTERPRISE",
            service_level="EXPRESS",
            order_status="DELIVERED",
            origin_code="JFK",
            destination_code="LAX",
            weight_kg=Decimal("2.0"),
            expected_shipping_cost=Decimal("31.3600"),
            promised_delivery_at=base + timedelta(hours=24),
            delivered_at=base + timedelta(hours=20),
            source_updated_at=base + timedelta(hours=20),
        )
        # 2. In-transit updated within 48h (NOT stalled)
        o2 = Order(
            raw_record_id=_raw(2, "ORD-FRESH-1").id,
            source_order_id="ORD-FRESH-1",
            tracking_number="TRK-FRESH-1",
            carrier_code="UPS",
            customer_id="C2",
            customer_tier="STANDARD",
            service_level="GROUND",
            order_status="DISPATCHED",
            origin_code="ORD",
            destination_code="DFW",
            weight_kg=Decimal("2.0"),
            expected_shipping_cost=Decimal("14.4100"),
            promised_delivery_at=base + timedelta(hours=72),
            source_updated_at=base,
        )
        # 3. Overdue undelivered & stalled > 48h
        o3 = Order(
            raw_record_id=_raw(3, "ORD-STALE-1").id,
            source_order_id="ORD-STALE-1",
            tracking_number="TRK-STALE-1",
            carrier_code="DHL",
            customer_id="C3",
            customer_tier="ENTERPRISE",
            service_level="PRIORITY",
            order_status="DISPATCHED",
            origin_code="LAX",
            destination_code="SEA",
            weight_kg=Decimal("2.0"),
            expected_shipping_cost=Decimal("38.3040"),
            promised_delivery_at=base + timedelta(hours=36),
            source_updated_at=base,
        )
        db.add_all([o1, o2, o3])
        db.flush()

        db.add_all(
            [
                TrackingEvent(
                    raw_record_id=_raw(4, "E1").id,
                    order_id=o1.id,
                    carrier_code="FEDEX",
                    source_event_id="E1",
                    tracking_number="TRK-OOO-1",
                    event_type="DELIVERED",
                    event_timestamp=base + timedelta(hours=20),
                    received_at=base + timedelta(hours=21),
                ),
                TrackingEvent(
                    raw_record_id=_raw(5, "E2").id,
                    order_id=o1.id,
                    carrier_code="FEDEX",
                    source_event_id="E2",
                    tracking_number="TRK-OOO-1",
                    event_type="IN_TRANSIT",
                    event_timestamp=base + timedelta(hours=10),
                    received_at=base + timedelta(hours=25),  # arrived later
                ),
                TrackingEvent(
                    raw_record_id=_raw(6, "E3").id,
                    order_id=o2.id,
                    carrier_code="UPS",
                    source_event_id="E3",
                    tracking_number="TRK-FRESH-1",
                    event_type="OUT_FOR_DELIVERY",
                    event_timestamp=base + timedelta(hours=30),
                    received_at=base + timedelta(hours=30),
                ),
                TrackingEvent(
                    raw_record_id=_raw(7, "E4").id,
                    order_id=o3.id,
                    carrier_code="DHL",
                    source_event_id="E4",
                    tracking_number="TRK-STALE-1",
                    event_type="DELAYED",
                    event_timestamp=base + timedelta(hours=2),
                    received_at=base + timedelta(hours=2),
                ),
            ]
        )
        db.commit()

    # Reference time = base + 60h:
    # - o1 is DELIVERED on time -> NO SLA, NO STALLED
    # - o2 last event at +30h (30h ago <= 48h), promised +72h -> NO SLA, NO STALLED
    # - o3 last event at +2h (58h ago > 48h), promised +36h -> BOTH SLA_BREACH_ENTERPRISE & STALLED_SHIPMENT
    res = client.post(
        "/api/v1/reconciliation/run",
        json={"reference_time": (base + timedelta(hours=60)).isoformat()},
    )
    assert res.status_code == 200
    excs = client.get("/api/v1/reconciliation/exceptions").json()["items"]
    keys = {e["exception_key"] for e in excs}
    assert keys == {"SLA_BREACH:ORD-STALE-1", "STALLED_SHIPMENT:ORD-STALE-1"}


def test_overlapping_cancelled_and_duplicate_invoice_no_double_counting(
    api_client,
) -> None:
    client, SessionLocal = api_client
    base = datetime(2026, 12, 1, 8, 0, 0, tzinfo=timezone.utc)

    with SessionLocal() as db:
        batch = IngestionBatch(
            batch_key="TEST_P3_OVERLAP",
            source_system="ERP_ORDERS",
            file_name="ov.json",
            file_sha256="3" * 64,
            status="COMPLETED",
            started_at=base,
        )
        db.add(batch)
        db.flush()
        raw = RawRecord(
            batch_id=batch.id,
            source_system="ERP_ORDERS",
            source_record_id="ORD-CANC-OV",
            record_index=1,
            payload_hash="4" * 64,
            raw_payload={},
            ingestion_status="ACCEPTED",
        )
        db.add(raw)
        db.flush()

        order = Order(
            raw_record_id=raw.id,
            source_order_id="ORD-CANC-OV",
            tracking_number="TRK-CANC-OV",
            carrier_code="FEDEX",
            customer_id="C1",
            customer_tier="STANDARD",
            service_level="GROUND",
            order_status="CANCELLED",
            origin_code="JFK",
            destination_code="LAX",
            weight_kg=Decimal("5.0"),
            expected_shipping_cost=Decimal("17.8750"),
            promised_delivery_at=base + timedelta(hours=72),
            source_updated_at=base,
        )
        db.add(order)
        db.flush()

        # Invoice within tolerance if active, but order is CANCELLED -> only CANCELLED_ORDER_BILLED
        inv = Invoice(
            raw_record_id=raw.id,
            order_id=order.id,
            carrier_code="FEDEX",
            source_invoice_id="CINV-CANC-OV-1",
            invoice_number="INV-CANC-OV-1",
            tracking_number="TRK-CANC-OV",
            source_order_id="ORD-CANC-OV",
            billed_amount=Decimal("25.0000"),
            base_charge=Decimal("25.0000"),
            invoice_date=base + timedelta(days=1),
        )
        db.add(inv)
        db.commit()

    client.post("/api/v1/reconciliation/run", json={"reference_time": base.isoformat()})
    summary = client.get("/api/v1/reconciliation/summary").json()
    assert summary["total_exceptions"] == 1
    assert Decimal(summary["total_exposure_usd"]) == Decimal("25.0000")


def test_exception_lifecycle_transitions_and_audit_log(api_client) -> None:
    client, SessionLocal = api_client
    base = datetime(2026, 12, 1, 8, 0, 0, tzinfo=timezone.utc)

    with SessionLocal() as db:
        batch = IngestionBatch(
            batch_key="TEST_P3_LIFE",
            source_system="CARRIER_BILLING",
            file_name="life.json",
            file_sha256="5" * 64,
            status="COMPLETED",
            started_at=base,
        )
        db.add(batch)
        db.flush()
        raw = RawRecord(
            batch_id=batch.id,
            source_system="CARRIER_BILLING",
            source_record_id="CINV-LIFE-1",
            record_index=1,
            payload_hash="6" * 64,
            raw_payload={},
            ingestion_status="ACCEPTED",
        )
        db.add(raw)
        db.flush()
        db.add(
            Invoice(
                raw_record_id=raw.id,
                carrier_code="UPS",
                source_invoice_id="CINV-LIFE-1",
                invoice_number="INV-LIFE-1",
                tracking_number="TRK-LIFE-ORPHAN",
                billed_amount=Decimal("40.0000"),
                base_charge=Decimal("40.0000"),
                invoice_date=base,
            )
        )
        db.commit()

    client.post("/api/v1/reconciliation/run", json={"reference_time": base.isoformat()})
    exc_id = client.get("/api/v1/reconciliation/exceptions").json()["items"][0]["id"]

    # OPEN -> INVESTIGATING -> DISPUTE_READY -> RESOLVED
    r1 = client.patch(
        f"/api/v1/reconciliation/exceptions/{exc_id}/status",
        json={"status": "INVESTIGATING", "notes": "Checking carrier manifest"},
    )
    assert r1.status_code == 200 and r1.json()["status"] == "INVESTIGATING"

    r2 = client.patch(
        f"/api/v1/reconciliation/exceptions/{exc_id}/status",
        json={"status": "DISPUTE_READY"},
    )
    assert r2.status_code == 200 and r2.json()["status"] == "DISPUTE_READY"

    r3 = client.patch(
        f"/api/v1/reconciliation/exceptions/{exc_id}/status",
        json={"status": "RESOLVED"},
    )
    assert r3.status_code == 200 and r3.json()["status"] == "RESOLVED"
    assert r3.json()["resolved_at"] is not None

    # Invalid transition RESOLVED -> OPEN rejected
    r_bad = client.patch(
        f"/api/v1/reconciliation/exceptions/{exc_id}/status",
        json={"status": "OPEN"},
    )
    assert r_bad.status_code == 400
    assert r_bad.json()["error"]["code"] == "INVALID_STATE_TRANSITION"

    with SessionLocal() as db:
        audit_cnt = db.scalar(
            select(func.count(AuditLog.id)).where(
                AuditLog.entity_id == exc_id,
                AuditLog.action == "EXCEPTION_STATUS_TRANSITION",
            )
        )
        assert audit_cnt == 3
